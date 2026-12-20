"""The LiveKit worker. One job per call; it joins only rooms that ask for it by name.

Run: uv run --env-file .env python -m app.voice.worker dev
"""

import asyncio
import json
import logging
import os
import time
from collections.abc import AsyncIterable, AsyncIterator
from dataclasses import dataclass
from typing import Any

from livekit import rtc
from livekit.agents import (
    Agent,
    AgentServer,
    AgentSession,
    FlushSentinel,
    JobContext,
    JobProcess,
    ModelSettings,
    cli,
    llm,
    room_io,
)
from livekit.plugins import cartesia, deepgram, silero

from ..concierge.indic import REGIONAL
from ..concierge.lines import LINES, Language, language_of
from ..visitors import worker_headers
from . import AGENT_NAME
from .brain import Brain
from .opener import Opener
from .speech import speakable
from .whole_turn import WholeTurnSTT

logger = logging.getLogger("max.voice")

SCREEN_TOPIC = "max.turn"
# Samar: a warm Indian male Hindi voice
VOICE = "f5a7e270-a91b-463e-8997-8ed08b6a6a77"
TTS_MODEL = "sonic-3.6-2026-08-27"  # pinned: with "latest" the plugin drops some settings
VOICE_LANGUAGE: dict[Language, str] = {
    "hinglish": "hi", "en": "en", "ta": "ta", "te": "te", "bn": "bn", "mr": "mr"
}  # fmt: skip
KEYTERMS = [
    "Myntra", "cashback", "gift card", "tracked", "claim", "Maximize", "order", "UPI", "Ajio", "validation",
    "Flipkart", "Nykaa", "Tata Cliq", "Croma", "FirstCry", "boAt"
]  # fmt: skip
RESUMED: dict[Language, str] = {
    "hinglish": "Haan boliye, main sun raha hoon.",
    "en": "Yes, I'm listening.",
    "ta": "சொல்லுங்க, நான் கேட்கிறேன்.",
    "te": "చెప్పండి, నేను వింటున్నాను.",
    "bn": "হ্যাঁ বলুন, আমি শুনছি।",
    "mr": "हो बोला, मी ऐकतोय.",
}
MAX_CALL_SECONDS = 5 * 60  # a forgotten call would otherwise cost money until someone noticed
TIME_UP: dict[Language, str] = {
    "hinglish": "Is demo mein call paanch minute ki hoti hai. Aap chat mein poochh sakte hain.",
    "en": "Calls in this demo last five minutes. You can keep going in the chat.",
    "ta": "இந்த demo-ல call அஞ்சு நிமிஷம் தான். நீங்க chat-ல கேட்கலாம்.",
    "te": "ఈ demo లో call ఐదు నిమిషాలే. మీరు chat లో అడగవచ్చు.",
    "bn": "এই demo-তে call পাঁচ মিনিটের। আপনি chat-এ জিজ্ঞেস করতে পারেন।",
    "mr": "या demo मध्ये call पाच मिनिटांचा असतो. तुम्ही chat मध्ये विचारू शकता.",
}
NONE_LEFT: dict[Language, str] = {
    "hinglish": "Aaj ke liye demo ki limit poori ho gayi hai. Kal phir baat karte hain.",
    "en": "This demo has reached its limit for today. Please try again tomorrow.",
    "ta": "இன்னைக்கு demo limit முடிஞ்சிருச்சு. நாளைக்கு பேசலாம்.",
    "te": "ఈ రోజుకి demo limit అయిపోయింది. రేపు మాట్లాడదాం.",
    "bn": "আজকের demo limit শেষ হয়ে গেছে। কাল আবার কথা হবে।",
    "mr": "आजची demo limit संपली आहे. उद्या पुन्हा बोलूया.",
}
MAX_CALLS = 2  # at once, on one worker: each call is its own process, with its own memory
TROUBLE: dict[Language, str] = {
    "hinglish": "Sorry, abhi check nahi ho pa raha. Ek baar phir bolenge?",
    "en": "Sorry, I couldn't check that just now. Could you say it again?",
    "ta": "Sorry, இப்போ check பண்ண முடியல. இன்னொரு தடவை சொல்றீங்களா?",
    "te": "Sorry, ఇప్పుడు check చేయలేకపోయాను. మళ్ళీ చెప్తారా?",
    "bn": "Sorry, এখন check করতে পারছি না। আরেকবার বলবেন?",
    "mr": "Sorry, आत्ता check करता आलं नाही. पुन्हा सांगाल का?",
}


class NoModel(llm.LLM[Any]):
    """LiveKit only replies when a session has a model. Ours is the backend, called from `Max.llm_node`."""

    def chat(self, **_: Any) -> llm.LLMStream:
        raise NotImplementedError("answers come from the backend")


@dataclass(frozen=True, slots=True)
class Early:
    """Work started before the turn was over, kept only if these turn out to be all its words."""

    words: str
    opener: asyncio.Task[str]
    routing: asyncio.Task[None]  # held so it isn't garbage collected; the backend keeps its result


class Max(Agent):
    def __init__(
        self,
        brain: Brain,
        opener: Opener,
        room: rtc.Room,
        voice: cartesia.TTS,
        language: Language = "hinglish",
    ) -> None:
        super().__init__(instructions="")
        self._brain = brain
        self._opener = opener
        self._room = room
        self._voice = voice
        self._language = language
        self._heard: list[str] = []
        self._early: Early | None = None
        self.none_left = asyncio.Event()  # no more answers today, so the call should end

    @property
    def language(self) -> Language:
        return self._language

    def _language_now(self, words: str) -> Language:
        """Hindi and English can change from turn to turn. A regional call listens in its one language."""
        if self._language in REGIONAL:
            return self._language
        return language_of([words, *reversed(self._heard)], self._language)

    def get_ready(self, words: str) -> None:
        """Start on what may be the whole turn, during the pause that tells us whether it is.

        The pause stays as long as before, so nobody is cut off sooner; its time just isn't wasted.
        """
        words = words.strip()
        if not words or (self._early is not None and self._early.words == words):
            return
        if self._early is not None:
            self._early.opener.cancel()
        language = self._language_now(words)
        self._early = Early(
            words,
            opener=asyncio.create_task(self._opener.line(words, language)),
            routing=asyncio.create_task(self._brain.prepare(words)),
        )

    async def show(self, event: dict[str, Any]) -> None:
        """Send an event to the page. A lost caption must never stop the voice."""
        try:
            await self._room.local_participant.send_text(
                json.dumps(event, ensure_ascii=False), topic=SCREEN_TOPIC
            )
        except Exception:
            logger.warning("could not send %s to the page", event.get("type"), exc_info=True)

    async def llm_node(
        self, chat_ctx: llm.ChatContext, tools: list[llm.Tool], model_settings: ModelSettings
    ) -> AsyncIterator[str | FlushSentinel]:
        said = next((i.text_content for i in reversed(chat_ctx.messages()) if i.role == "user"), None)
        if not said or not said.strip():
            return
        started = time.perf_counter()
        self._heard.append(said)
        self._language = self._language_now(said)
        await self.show({"type": "heard", "text": said})
        early, self._early = self._early, None
        if early is not None and early.words == said.strip():
            opener = early.opener
        else:
            opener = asyncio.create_task(self._opener.line(said, self._language))
        try:
            async for event in self._brain.ask(said):
                event["ms"] = round((time.perf_counter() - started) * 1000)
                if event["type"] == "thinking":
                    line = await opener
                    await self.show(event | {"text": line})
                    yield line
                    yield FlushSentinel()  # speak it now, not when the answer arrives
                elif event["type"] == "reply":
                    self._language = event.get("language", self._language)
                    await self.show(event)
                    yield event["reply"]
                elif event["type"] == "limit":
                    self.none_left.set()
                else:
                    logger.error("no answer from the backend: %s", event.get("detail"))
                    text = TROUBLE[self._language]
                    await self.show({"type": "reply", "reply": text, "verified": True, "cards": []})
                    yield text
        finally:
            opener.cancel()

    async def tts_node(
        self, text: AsyncIterable[str], model_settings: ModelSettings
    ) -> AsyncIterator[rtc.AudioFrame]:
        language = self._language
        self._voice.update_options(language=VOICE_LANGUAGE[language])

        async def spoken() -> AsyncIterator[str]:
            # Each segment is one short, finished text, so it is safe to convert it whole.
            yield speakable("".join([chunk async for chunk in text]), language)

        async for frame in Agent.default.tts_node(self, spoken(), model_settings):
            yield frame


def prewarm(proc: JobProcess) -> None:
    proc.userdata["vad"] = silero.VAD.load(min_silence_duration=0.35)


def load(server: AgentServer) -> float:
    """Full at MAX_CALLS. Counting CPU instead turned calls away on a small or busy computer."""
    return len(server.active_jobs) / MAX_CALLS


server = AgentServer(setup_fnc=prewarm, num_idle_processes=1, load_fnc=load)


@server.rtc_session(agent_name=AGENT_NAME)
async def entrypoint(ctx: JobContext) -> None:
    try:
        meta = json.loads(ctx.job.metadata or "{}")
        conversation_id = str(meta["conversation_id"])
        visitor_id = str(meta["visitor"])
        language: Language = meta["language"] if meta.get("language") in VOICE_LANGUAGE else "hinglish"
    except (KeyError, TypeError, ValueError):
        logger.error("call rejected: no conversation in the dispatch")
        return

    # "hi" also hears English and Hinglish, but Tamil only as nonsense, so a regional call listens in its own
    # language. Deepgram's "multi" hears all of them, yet wrote a short "haan, file kar do" in Telugu letters,
    # even with hints.
    hearing = WholeTurnSTT(
        deepgram.STT(
            model="nova-3",
            language=language if language in REGIONAL else "hi",
            numerals=True,
            endpointing_ms=100,
            keyterm=KEYTERMS,
        )
    )
    voice = cartesia.TTS(
        model=TTS_MODEL,
        voice=VOICE,
        language=VOICE_LANGUAGE[language],
        sample_rate=24000,
        word_timestamps=False,
    )
    session: AgentSession[None] = AgentSession(
        stt=hearing,
        llm=NoModel(),
        tts=voice,
        vad=ctx.proc.userdata["vad"],
        turn_handling={
            "turn_detection": "vad",
            "endpointing": {"mode": "fixed", "min_delay": 0.9, "max_delay": 2.5},
            "interruption": {
                "mode": "adaptive",
                "min_duration": 0.35,
                "min_words": 0,
                "false_interruption_timeout": 0.8,
                "resume_false_interruption": True,
            },
            # Each turn is kept by the backend, so a turn must not be answered before it is final.
            "preemptive_generation": {"enabled": False},
        },
    )
    session.on("user_state_changed", lambda e: hearing.speaker_talking(e.new_state == "speaking"))

    backend = os.environ.get("MAX_BACKEND_URL", "http://127.0.0.1:8000")
    brain = Brain(backend, conversation_id, headers=worker_headers(visitor_id))
    agent = Max(brain, Opener(os.environ["SARVAM_API_KEY"]), ctx.room, voice, language)
    hearing.on_words = agent.get_ready
    await session.start(
        agent=agent,
        room=ctx.room,
        record=False,  # no call audio or transcripts kept in LiveKit Cloud
        room_options=room_io.RoomOptions(
            audio_input=room_io.AudioInputOptions(pre_connect_audio_timeout=1.0),
            delete_room_on_close=True,  # if a voice service fails for good, hang up rather than go silent
        ),
    )
    hello = RESUMED[language] if meta.get("resumed") else LINES["greeting"][language]
    await agent.show({"type": "reply", "reply": hello, "verified": True, "cards": []})
    session.say(hello)

    goodbye = NONE_LEFT
    try:  # if the caller leaves first, the job ends and this with it
        await asyncio.wait_for(agent.none_left.wait(), MAX_CALL_SECONDS)
    except TimeoutError:
        goodbye = TIME_UP
    try:
        await session.say(goodbye[agent.language], allow_interruptions=False)
    finally:
        await ctx.delete_room()


if __name__ == "__main__":
    cli.run_app(server)
