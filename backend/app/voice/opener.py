"""The quick first sentence, from Sarvam, spoken while the real answer is being prepared.

It may only say that Max heard the question and is checking. It never carries a fact: a line with a number, a
question or anything that sounds like an answer is thrown away for a fixed one.
"""

import logging
import re

import httpx2 as httpx

from ..concierge.guard import numbers_in
from ..concierge.hindi import to_digits
from ..concierge.lines import Language

logger = logging.getLogger("max.voice")

URL = "https://api.sarvam.ai/v1/chat/completions"
MODEL = "sarvam-105b-conversations"
MAX_WORDS = 14

_PROMPT = """\
You are Max, a friendly man helping with cashback in an Indian app. The user just said something. A \
colleague is looking up the answer right now. Say ONE short spoken line, 5 to 10 words, that shows you heard \
what they want and that you are checking it.
Rules: never answer, promise or guess; no numbers, dates or amounts; no question; no greeting. End with a \
full stop. """
# The other languages use their fixed line: `is_safe` can't read what Sarvam would write in them.
_STYLE: dict[Language, str] = {
    "hinglish": (
        "Write casual Hinglish in Latin letters, "
        'e.g. "Achha, Myntra ka cashback. Ek second, check karta hoon."'
    ),
    "en": 'Write English, e.g. "Right, your Myntra cashback. Let me check."',
}
FALLBACK: dict[Language, str] = {
    "hinglish": "Achha, ek second, main check karta hoon.",
    "en": "Right, one second, let me check.",
    "ta": "சரி, ஒரு நிமிஷம், check பண்றேன்.",
    "te": "సరే, ఒక్క నిమిషం, check చేస్తాను.",
    "bn": "আচ্ছা, এক সেকেন্ড, check করছি।",
    "mr": "बरं, एक सेकंद, मी check करतो.",
}

_CHECKING = re.compile(r"\b(check|checking|dekhta|dekh|look|looking|compare)\b", re.IGNORECASE)
_SOUNDS_LIKE_AN_ANSWER = re.compile(
    r"\b(milega|mil jayega|mil jaega|aa jayega|ho jayega|ho gaya|pakka|guarantee\w*|definitely|will"
    r"|don't worry|chinta|tension|wait karo|file karo|claim karo|kar do|best|better"
    r"|sahi hai|should|approved|rejected)\b",
    re.IGNORECASE,
)


def is_safe(line: str) -> bool:
    return (
        bool(_CHECKING.search(line))
        and not numbers_in(to_digits(line))
        and "?" not in line
        and not _SOUNDS_LIKE_AN_ANSWER.search(line)
        and len(line.split()) <= MAX_WORDS
        and line.isascii()  # the caption is in Latin letters, like the rest of the chat
    )


class Opener:
    def __init__(self, api_key: str, http: httpx.AsyncClient | None = None) -> None:
        self._headers = {"api-subscription-key": api_key}
        self._http = http or httpx.AsyncClient(timeout=1.0)

    async def line(self, user_text: str, language: Language) -> str:
        """A safe opening line; the fixed one if Sarvam is slow, down or says too much."""
        if language not in _STYLE:
            return FALLBACK[language]
        try:
            response = await self._http.post(
                URL,
                headers=self._headers,
                json={
                    "model": MODEL,
                    "max_tokens": 60,
                    "messages": [
                        {"role": "system", "content": _PROMPT + _STYLE[language]},
                        {"role": "user", "content": user_text},
                    ],
                },
            )
            response.raise_for_status()
            line = str(response.json()["choices"][0]["message"]["content"]).strip().strip('"')
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError) as e:
            logger.warning("opener failed: %s", type(e).__name__)
            return FALLBACK[language]
        if not is_safe(line):
            logger.info("opener replaced: not safe to say")
            return FALLBACK[language]
        return line
