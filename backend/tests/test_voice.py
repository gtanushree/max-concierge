"""The voice layer without any service: what is said, what may be said first, and in what order."""

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any, cast

import httpx2 as httpx
import pytest
from livekit.agents import FlushSentinel, llm
from livekit.agents.stt import SpeechData, SpeechEvent, SpeechEventType

from app.voice.brain import Brain
from app.voice.opener import FALLBACK, Opener, is_safe
from app.voice.speech import speakable
from app.voice.whole_turn import TurnGate
from app.voice.worker import TROUBLE, Max


@pytest.mark.parametrize(
    ("text", "language", "expected"),
    [
        (
            "Abhi wait karo. 2 Jan 2027 tak tracked na dikhe to claim file karo (R-087).",
            "hinglish",
            "Abhi wait karo. दो January tak tracked na dikhe to claim file karo.",
        ),
        (
            "₹4,000 ke order pe ₹213 bachega.",
            "hinglish",
            "चार हज़ार rupaye ke order pe दो सौ तेरह rupaye bachega.",
        ),
        ("Chance 85% hai, Rule R-114 dekho.", "hinglish", "Chance पचासी percent hai, Rule dekho."),
        ("Claim by 9 Jan (rules R-087, R-088).", "en", "Claim by 9th of January."),
        (
            "You save ₹4,213.50 on it.",
            "en",
            "You save four thousand two hundred thirteen point five rupees on it.",
        ),
        ("R-087 says so.", "en", "this rule says so."),
        ("45–90 din lagte hain.", "hinglish", "पैंतालीस se नब्बे din lagte hain."),
        (
            "Aapka Flipkart order OD-9474-1443 (₹3,998, 20 Dec) track nahi hua. (R\u2011201)",
            "hinglish",
            "Aapka Flipkart order (तीन हज़ार नौ सौ अट्ठानवे rupaye, बीस December) track nahi hua.",
        ),
        ("21 days left.", "en", "twenty-one days left."),
    ],
)
def test_speakable(text: str, language: Any, expected: str) -> None:
    assert speakable(text, language) == expected


@pytest.mark.parametrize(
    ("line", "safe"),
    [
        ("Achha, Myntra ka cashback. Ek second, check karta hoon.", True),
        ("Right, your last day to claim. Let me check.", True),
        ("Cashback pakka milega, check karta hoon.", False),
        ("Wait karo, main check karta hoon.", False),
        ("Do din mein check karta hoon.", False),  # a number, as a word
        ("Ek second, 10 Dec ka order check karta hoon.", False),
        ("Kaunsa order check karun?", False),
        ("Samajh gaya.", False),  # doesn't say he's checking
        ("अच्छा, check करता हूँ।", False),
    ],
)
def test_the_opener_can_never_carry_an_answer(line: str, safe: bool) -> None:
    assert is_safe(line) is safe


def opener_with(handler: Any) -> Opener:
    return Opener("test-key", http=httpx.AsyncClient(transport=httpx.MockTransport(handler)))


def says(line: str) -> httpx.Response:
    return httpx.Response(200, json={"choices": [{"message": {"content": line}}]})


def test_opener_falls_back_when_sarvam_fails_or_says_too_much() -> None:
    def slow(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    good = "Achha, main check karta hoon."
    for handler, expected in [
        (lambda _: says(good), good),
        (lambda _: says("Cashback mil jayega, check kar liya."), FALLBACK["hinglish"]),
        (lambda _: httpx.Response(500), FALLBACK["hinglish"]),
        (lambda _: httpx.Response(200, json={}), FALLBACK["hinglish"]),
        (slow, FALLBACK["hinglish"]),
    ]:
        assert asyncio.run(opener_with(handler).line("cashback nahi aaya", "hinglish")) == expected


def test_brain_reads_events_and_reports_failures() -> None:
    async def ask(handler: Any) -> list[dict[str, Any]]:
        http = httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="http://backend")
        return [e async for e in Brain("", "c1", http).ask("hi")]

    body = '{"type": "thinking"}\n{"type": "reply", "reply": "ok"}\n'
    seen: list[dict[str, Any]] = []

    def ok(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        return httpx.Response(200, text=body)

    assert [e["type"] for e in asyncio.run(ask(ok))] == ["thinking", "reply"]
    assert seen == [{"message": "hi", "conversation_id": "c1"}]
    assert asyncio.run(ask(lambda _: httpx.Response(404)))[0]["type"] == "error"


class FakeBrain:
    def __init__(self, *events: dict[str, Any]) -> None:
        self.events = events
        self.prepared: list[str] = []

    async def prepare(self, message: str) -> None:
        self.prepared.append(message)

    async def ask(self, message: str) -> AsyncIterator[dict[str, Any]]:
        for event in self.events:
            yield dict(event)


class FakeOpener:
    def __init__(self) -> None:
        self.asked: list[str] = []

    async def line(self, user_text: str, language: str) -> str:
        self.asked.append(user_text)
        return f"opener in {language}"


def turn(said: str, *events: dict[str, Any]) -> tuple[list[Any], list[dict[str, Any]]]:
    """What one user turn makes Max say, and what the page is shown."""

    async def run() -> tuple[list[Any], list[dict[str, Any]]]:
        agent = Max(cast(Any, FakeBrain(*events)), cast(Any, FakeOpener()), cast(Any, None), cast(Any, None))
        shown: list[dict[str, Any]] = []

        async def show(event: dict[str, Any]) -> None:
            shown.append(event)

        agent.show = show  # type: ignore[method-assign]
        ctx = llm.ChatContext.empty()
        ctx.add_message(role="user", content=said)
        return [c async for c in agent.llm_node(ctx, [], cast(Any, None))], shown

    return asyncio.run(run())


def test_a_slow_answer_gets_an_opener_spoken_on_its_own() -> None:
    spoken, shown = turn(
        "when is my last day to claim?", {"type": "thinking"}, {"type": "reply", "reply": "Claim by 9 Jan."}
    )
    assert spoken[0] == "opener in en"
    assert isinstance(spoken[1], FlushSentinel)  # without this it would wait for the answer
    assert spoken[2] == "Claim by 9 Jan."
    assert [e["type"] for e in shown] == ["heard", "thinking", "reply"]


def test_a_quick_answer_gets_no_opener() -> None:
    spoken, _ = turn("hello", {"type": "reply", "reply": "Hi!"})
    assert spoken == ["Hi!"]


def test_a_backend_failure_is_said_not_guessed() -> None:
    spoken, shown = turn("cashback nahi aaya", {"type": "error", "detail": "down"})
    assert spoken == [TROUBLE["hinglish"]]
    assert "down" not in json.dumps(shown)


def _final(text: str) -> SpeechEvent:
    return SpeechEvent(
        SpeechEventType.FINAL_TRANSCRIPT, "r", [SpeechData(language=cast(Any, "hi"), text=text)]
    )


def _turns(events: list[SpeechEvent]) -> list[str]:
    return [e.alternatives[0].text for e in events if e.type == SpeechEventType.FINAL_TRANSCRIPT]


def test_a_repeated_last_word_is_not_a_second_turn() -> None:
    gate = TurnGate()
    gate.on_event(_final("अगर tracked दिखा रहा हो तो"))
    assert _turns(gate.on_flush()) == ["अगर tracked दिखा रहा हो तो"]
    assert _turns(gate.on_event(_final("तो?"))) == []  # late repeat, nobody spoke
    assert _turns(gate.on_event(_final("cashback"))) == ["cashback"]  # late new words still count


def test_saying_the_same_word_again_is_a_new_turn() -> None:
    gate = TurnGate()
    gate.on_event(_final("तो?"))
    assert _turns(gate.on_flush()) == ["तो?"]
    gate.on_speaker(True)
    gate.on_event(_final("तो?"))
    gate.on_speaker(False)
    assert _turns(gate.on_flush()) == ["तो?"]


@pytest.mark.parametrize(
    ("early", "asked"),
    [
        (["Myntra ka", "Myntra ka cashback"], ["Myntra ka cashback"]),  # ready before the turn ended
        (["Myntra ka"], ["Myntra ka", "Myntra ka cashback"]),  # they went on: start again on all of it
    ],
)
def test_the_pause_after_speech_is_used_to_get_ready(early: list[str], asked: list[str]) -> None:
    async def run() -> tuple[list[str], list[str]]:
        brain, opener = FakeBrain({"type": "thinking"}, {"type": "reply", "reply": "ok"}), FakeOpener()
        agent = Max(cast(Any, brain), cast(Any, opener), cast(Any, None), cast(Any, None))

        async def show(event: dict[str, Any]) -> None: ...

        agent.show = show  # type: ignore[method-assign]
        for words in early:
            agent.get_ready(words)
            agent.get_ready(words)  # repeated finals don't repeat the work
        if len(early) == 1:
            await asyncio.sleep(0)
        ctx = llm.ChatContext.empty()
        ctx.add_message(role="user", content="Myntra ka cashback")
        _ = [c async for c in agent.llm_node(ctx, [], cast(Any, None))]
        await asyncio.sleep(0)
        return opener.asked, brain.prepared

    opened, prepared = asyncio.run(run())
    assert opened == asked and prepared == early


def test_running_out_of_messages_is_not_an_error_to_retry() -> None:
    def none_left(_: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"detail": "none left"})

    async def ask() -> list[dict[str, Any]]:
        http = httpx.AsyncClient(transport=httpx.MockTransport(none_left), base_url="http://test")
        return [event async for event in Brain("", "c", http).ask("hi")]

    assert asyncio.run(ask()) == [{"type": "limit"}]
