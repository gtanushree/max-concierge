"""Fact check on Claude's replies, before the user sees them.

1. Every number must appear in a tool result or in what the user said.
2. Every date (e.g. "10 Jan") must be a date that appears there too, as a whole. Check 1 alone would let
   "claim by 10 Jan" through because the rule text says "before the 10th".

Deliberately strict and simple. A false alarm costs one rewrite; a made-up date or amount costs trust.
"""

import re
import unicodedata
from collections.abc import Iterable
from decimal import Decimal

from .hindi import counts_in_words, to_digits, unread_scales
from .indic import SCRIPT, spelled_numbers
from .lines import Language

# 4000 · 4,000 · 1,50,000 · 335.56 · 087 (from "R-087")
_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
# Links are not facts: digits inside a URL (ids, dates in paths) must not count either way.
_URL = re.compile(r"https?://\S+")

_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
_MONTH = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"
_DAY = r"(\d{1,2})(?:st|nd|rd|th)?"
_DAY_MONTH = re.compile(rf"\b{_DAY}[\s-]+(?:of\s+)?{_MONTH}", re.IGNORECASE)  # 9 Jan, 9-Jan, 9th of January
_MONTH_DAY = re.compile(rf"\b{_MONTH}[\s-]+{_DAY}\b", re.IGNORECASE)  # Jan 9, January 9th
_ISO = re.compile(r"\b\d{4}-(\d{2})-(\d{2})\b")  # 2027-01-09

_SLASHED = re.compile(r"\b(?!24/7\b)(\d{1,2})/(\d{1,2})(?:/\d{2,4})?\b")  # 9/1
_DAY_ONLY = re.compile(r"\b(\d{1,2})\s+(?:tarikh|tareekh|taarikh)\b", re.IGNORECASE)  # 9 tarikh
# "The tenth of January": no source writes a date like this, so it can't be checked.
_ORDINAL = (
    r"(?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|eleventh|twelfth|\w+teenth|twentieth"
    r"|thirtieth)"
)
_DATE_IN_WORDS = re.compile(rf"\b{_ORDINAL}\s+(?:of\s+)?{_MONTH}|\b{_MONTH}\s+{_ORDINAL}\b", re.IGNORECASE)


def _normalise(token: str) -> str:
    """'4,000' -> '4000', '087' -> '87', '12.50' -> '12.5'."""
    return format(Decimal(token.replace(",", "").rstrip(",")).normalize(), "f")


def numbers_in(text: str) -> list[str]:
    """Normalised numbers in `text`, outside links, in order (repeats kept)."""
    return [_normalise(m.group()) for m in _NUMBER.finditer(_URL.sub(" ", text))]


def dates_in(text: str) -> list[str]:
    """Day-and-month dates in `text` as '9 Jan', outside links, in order of appearance."""
    text = _URL.sub(" ", text)
    found: list[tuple[int, str]] = []
    for m in _DAY_MONTH.finditer(text):
        found.append((m.start(), f"{int(m.group(1))} {m.group(2).title()}"))
    for m in _MONTH_DAY.finditer(text):
        found.append((m.start(), f"{int(m.group(2))} {m.group(1).title()}"))
    for m in _ISO.finditer(text):
        month = int(m.group(1))
        if 1 <= month <= 12:
            found.append((m.start(), f"{int(m.group(2))} {_MONTHS[month - 1].title()}"))
    for m in _SLASHED.finditer(text):
        day, month = int(m.group(1)), int(m.group(2))
        if 1 <= day <= 31 and 1 <= month <= 12:
            found.append((m.start(), f"{day} {_MONTHS[month - 1].title()}"))
    return [d for _, d in sorted(found)]


def other_script(text: str, language: Language) -> bool:
    """Letters that don't belong in a reply in this language. English words are fine in all of them."""
    allowed = ("LATIN", SCRIPT[language]) if language in SCRIPT else ("LATIN",)
    return any(c.isalpha() and not unicodedata.name(c, "").startswith(allowed) for c in text)


# Words about how to write a reply, which no reply to a user needs.
_NOTES = re.compile(
    r"\b(?:\d+ words|markdown|hinglish|latin letters|rule id|only_if_asked|the user|user (?:ne|ko|ka)"
    r"|short sentences?)\b",
    re.IGNORECASE,
)


def has_notes(text: str) -> bool:
    """Claude's notes to itself instead of, or before, the reply. A reply is one short paragraph.

    Seen once in live tests: "Hinglish reply, under 30 words, no markdown", then the reply.
    """
    return "\n" in text.strip() or bool(_NOTES.search(text))


def unverified_numbers(reply: str, sources: Iterable[str]) -> list[str]:
    """Numbers and dates in `reply` that the sources don't back, each once."""
    spelled = spelled_numbers(reply)  # these could be right, but only digits can be checked
    sources = list(sources)
    spoken = {str(n) for s in sources for n in counts_in_words(s)}
    in_words = [str(n) for n in counts_in_words(reply)]
    reply = to_digits(reply)  # so "do sau rupaye" is checked like "₹200"
    sources = [to_digits(s) for s in sources]
    allowed_numbers = {n for s in sources for n in numbers_in(s)}
    allowed_dates = {d for s in sources for d in dates_in(s)}
    bad = [n for n in numbers_in(reply) if n not in allowed_numbers]
    bad += [d for d in dates_in(reply) if d not in allowed_dates]
    bad += [n for n in in_words if n not in allowed_numbers | spoken]
    bad += [m.group() for m in _DATE_IN_WORDS.finditer(reply)]
    allowed_days = {d.split()[0] for d in allowed_dates}
    allowed_days |= {_normalise(m.group(1)) for s in sources for m in _DAY_ONLY.finditer(s)}
    bad += [m.group() for m in _DAY_ONLY.finditer(reply) if _normalise(m.group(1)) not in allowed_days]
    unread = {w for s in sources for w in unread_scales(s)}
    bad += [w for w in unread_scales(reply) if w not in unread]
    return list(dict.fromkeys(bad + spelled))
