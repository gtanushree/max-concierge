"""What the voice should say for a reply: figures and dates in words, rule IDs and order numbers left out.

Only the text sent to the voice changes. The caption and the fact check keep the reply as written.
"""

import re
from decimal import Decimal

from ..concierge.hindi import in_words
from ..concierge.lines import Language

_EN_SMALL = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
    "seventeen eighteen nineteen"
).split()
_EN_TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()
_MONTHS = ("January February March April May June July August September October November December").split()
_MONTH_OF = {m[:3].lower(): m for m in _MONTHS}

_RULE_ID = r"R-\d+"
_RULE_IDS = rf"{_RULE_ID}(?:\s*(?:,|and|aur|&)\s*{_RULE_ID})*"
_RULE_IN_BRACKETS = re.compile(rf"\s*[(\[](?:[Rr]ules?:?\s*)?{_RULE_IDS}[)\]]")
_RULE_NAMED = re.compile(rf"\b(?:([Rr]ules?)\s+)?{_RULE_IDS}")
_ORDER_NUMBER = re.compile(r"\s*\b[A-Z]{2,}-?\d[\dA-Z]*(?:-\d+)*\b")  # OD-9474-1443
_HYPHENS = str.maketrans("\u2010\u2011", "--")  # the model sometimes types these in "R-201"
_DATE = re.compile(
    r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b(?:,?\s+\d{4}\b)?",
    re.IGNORECASE,
)
_RUPEES = re.compile(r"(?:₹|\bRs\.?)\s*(\d(?:[\d,]*\d)?(?:\.\d+)?)", re.IGNORECASE)
_PERCENT = re.compile(r"(\d+(?:\.\d+)?)\s*%")
_NUMBER = re.compile(r"(?<![\w.-])\d(?:[\d,]*\d)?(?:\.\d+)?(?!\w)")
_RANGE = re.compile(r"(?<=\d)\s*[\u2013-]\s*(?=\d)")
# Named in English in every language: people say "nine January" and "four thousand" in Tamil or Bengali too.
_THIS_RULE: dict[Language, str] = {
    "hinglish": "is rule", "en": "this rule", "ta": "இந்த rule", "te": "ఈ rule", "bn": "এই rule",
    "mr": "हा rule"
}  # fmt: skip
_MARKUP = re.compile(r"[*_`#]")


def speakable(text: str, language: Language) -> str:
    def date(m: re.Match[str]) -> str:
        month = _MONTH_OF[m.group(2).lower()]
        day = int(m.group(1))
        if language == "hinglish":
            return f"{in_words(day)} {month}"
        return f"{_ordinal(day)} of {month}" if language == "en" else f"{_english(day)} {month}"

    text = _MARKUP.sub("", text.translate(_HYPHENS))
    text = _RULE_IN_BRACKETS.sub("", text)
    text = _RULE_NAMED.sub(lambda m: m.group(1) or _THIS_RULE[language], text)
    text = _ORDER_NUMBER.sub("", text)
    text = _DATE.sub(date, text)
    text = _RANGE.sub(" se " if language == "hinglish" else " to ", text)
    text = _RUPEES.sub(
        lambda m: f"{_words(m.group(1), language)} {'rupaye' if language == 'hinglish' else 'rupees'}", text
    )
    text = _PERCENT.sub(lambda m: f"{_words(m.group(1), language)} percent", text)
    text = _NUMBER.sub(lambda m: _words(m.group(), language), text)
    return re.sub(r"\s+", " ", text).strip()


def _words(figure: str, language: Language) -> str:
    whole, _, decimals = format(Decimal(figure.replace(",", "")), "f").partition(".")
    small = in_words if language == "hinglish" else _english
    spoken = small(int(whole))
    if decimals.strip("0"):
        point = "दशमलव" if language == "hinglish" else "point"
        spoken += f" {point} " + " ".join(small(int(d)) for d in decimals.rstrip("0"))
    return spoken


def _english(number: int) -> str:
    """4213 -> 'four thousand two hundred thirteen', in the Indian system."""
    if number < 20:
        return _EN_SMALL[number]
    if number < 100:
        tens, ones = divmod(number, 10)
        return _EN_TENS[tens] + (f"-{_EN_SMALL[ones]}" if ones else "")
    for size, name in ((10_000_000, "crore"), (100_000, "lakh"), (1000, "thousand"), (100, "hundred")):
        if number >= size:
            head, rest = divmod(number, size)
            return f"{_english(head)} {name}" + (f" {_english(rest)}" if rest else "")
    raise AssertionError(number)


def _ordinal(day: int) -> str:
    """The voice reads '2nd of January' correctly, so these stay as digits."""
    suffix = "th" if 11 <= day <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(day % 10, "th")
    return f"{day}{suffix}"
