"""Deterministic reading of an order date and an amount from a chat message.

Jev picks between options but can't pull values out of text, so this does that part. It only answers when
the message is unambiguous; anything else returns None and the Claude tool loop takes over.
"""

import re
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from typing import Literal

from .hindi import to_digits
from .indic import asks_about_last_date, names_a_month

_MONTHS = {
    m: i
    for i, m in enumerate(
        ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1
    )
}
# Real month names only, so "2 decide" is not 2 December.
_MONTH = (
    r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?"
    r"|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?(?![a-z])"
)
_DAY = r"(\d{1,2})(?:st|nd|rd|th)?"

_ISO = re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b")
# Indian order: day/month[/year]. No "." separator, so "4.5% off" is not 4 May.
# Not "10-11 din pehle", a range of days, and not "24/7".
_NUMERIC = re.compile(
    r"\b(?!24/7\b)(\d{1,2})[/-](\d{1,2})(?:[/-](\d{4}|\d{2}))?\b(?!\s*(?:din|days?|hafte|weeks?)\b)",
    re.IGNORECASE,
)
_DAY_MONTH = re.compile(rf"\b{_DAY}\s+(?:of\s+)?{_MONTH}(?:\s*,?\s*(\d{{4}}))?", re.IGNORECASE)
_MONTH_DAY = re.compile(rf"\b{_MONTH}\s+{_DAY}\b(?:\s*,?\s*(\d{{4}}))?", re.IGNORECASE)
_TODAY = re.compile(r"\b(today|aaj)\b", re.IGNORECASE)
_DAY_BEFORE = re.compile(r"\b(parso|parson|day before yesterday)\b", re.IGNORECASE)
_DAYS_AGO = re.compile(r"(?<![\w-])(\d{1,2})\s*(?:din\s+(?:pehle|pahle)|days?\s+ago)\b", re.IGNORECASE)
_DAY_ONLY = re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(?:tarikh|tareekh|taarikh)\b", re.IGNORECASE)
_YESTERDAY = re.compile(r"\b(yesterday|kal)\b", re.IGNORECASE)  # "kal" about a past order means yesterday

# "Should I file today?" isn't about when the order was placed. These day words count only beside the order
# itself ("kal order kiya", "aaj ka order") or as the whole answer ("kal hi").
_DAY_WORD = r"\b(?:today|aaj|parson?|day before yesterday|yesterday|kal)\b"
_ORDERED = (
    r"(?:\border(?:ed\b|\s+(?:kiya|kiye|kia|kari|kara|diya|hua|placed|किया|दिया|हुआ))"
    r"|\b(?:bought|purchased|placed|kharid\w*|khareed\w*|mangw\w*|mangay\w*)|खरीद|मंगवा|मंगाया)"
)
_FILLER = (
    r"(?:ko|hi|tha|ka|was|it|on|just|only|haan|yes|ji|ok|evening|morning|night|subah|shaam|raat|को|ही|था)"
)
_DAY_OF_THE_ORDER = re.compile(
    rf"{_DAY_WORD}[^,.?!।]{{0,40}}{_ORDERED}|{_ORDERED}[^,.?!।]{{0,30}}{_DAY_WORD}"
    rf"|{_DAY_WORD}(?:['\u2019]s)?\s+(?:(?:hi|ka|ki|का|की)\s+)*(?:order|purchase)\b"
    rf"|^\W*(?:{_FILLER}\W+)*{_DAY_WORD}(?:\W+{_FILLER})*\W*$",
    re.IGNORECASE,
)
# "2 Jan tak", "until 2 Jan", "aaj bhi": a limit or the present moment, not the day of the order.
_ANY_DAY = rf"(?:{_DAY}\s+(?:of\s+)?{_MONTH}|{_MONTH}\s+{_DAY}\b|\d{{1,2}}[/-]\d{{1,2}}|\b(?:aaj|kal|today))"
_NOT_THE_ORDER = re.compile(
    rf"{_ANY_DAY}\s+(?:tak|तक|bhi|भी)(?!\w)|\b(?:by|till|until|before|after)\s+(?:the\s+)?{_ANY_DAY}"
    rf"|{_ANY_DAY}\s+(?:(?:is|was|hi|to|the|my|meri|mera)\s+){{0,3}}(?:last\s+(?:day|date)|deadline|aakhri|akhri)\b"
    rf"|\b(?:last\s+(?:day|date)|deadline)\s+(?:\w+\s+){{0,3}}{_ANY_DAY}|\bmiss(?:ed)?\s+(?:the\s+)?{_ANY_DAY}"
    rf"|{_ANY_DAY}\s+ko\s+(?:app\s+)?(?:check|dekh\w*|file|claim|submit)\b",
    re.IGNORECASE,
)
# A date without a year further back than this is taken as the coming one: in December, "2 Jan" is next month.
_LOOK_BACK_DAYS = 183

_NUM = r"(\d[\d,]*(?:\.\d{1,2})?)(k?)"
_AMOUNTS = (
    re.compile(rf"(?:₹|\brs\.?|\binr\b|\brupees?\b)\s*{_NUM}(?![\d.])", re.IGNORECASE),  # ₹4,000 · Rs. 4000
    re.compile(rf"\b{_NUM}\s*(?:rs\b|rupees?\b|rup(?:aye|iye|aiye|ay|ya)\b|₹)", re.IGNORECASE),  # 4000 rs
    # 4k, but not a "4K TV"
    re.compile(
        r"\b(\d+(?:\.\d)?)(k)\b(?!\s*(?:tv|television|monitor|video|display|ultra|uhd|smart|led|oled)\b)",
        re.IGNORECASE,
    ),
)
# "20000 ka phone": three digits or more, so "15 ka" stays out, and not a model number as in "450 ke liye".
# Only read when we know the question is about paying.
_PRICE_OF = re.compile(
    r"(?<![\w.,])(\d[\d,]{2,})(?=\s+(?:ka|ki|ke(?!\s+liye)|का|की|के(?!\s+लिए))(?!\w))", re.IGNORECASE
)


UNCLEAR: Literal["unclear"] = "unclear"


def read_order_date(text: str, today: date) -> date | Literal["unclear"] | None:
    """Like `order_date`, but says when a date was named that we can't settle on. None means no date at all.

    The difference matters in a correction: after "10 Dec nahi, 12 Nov", an older message's date is wrong.
    """
    if asks_about_last_date(text):
        return None
    regional_month = names_a_month(text)
    text = _NOT_THE_ORDER.sub(" ", to_digits(text))
    found: set[date | None] = set()
    for m in _ISO.finditer(text):
        found.add(_make(int(m.group(1)), int(m.group(2)), int(m.group(3))))
    for m in _NUMERIC.finditer(text):
        if _ISO.search(text[max(0, m.start() - 5) : m.end() + 5]):
            continue  # part of an ISO date already counted
        year = _year(m.group(3))
        found.add(_resolve(int(m.group(1)), int(m.group(2)), year, today))
    for m in _DAY_MONTH.finditer(text):
        year = _year(m.group(3))
        found.add(_resolve(int(m.group(1)), _MONTHS[m.group(2).lower()[:3]], year, today))
    for m in _MONTH_DAY.finditer(text):
        year = _year(m.group(3))
        found.add(_resolve(int(m.group(2)), _MONTHS[m.group(1).lower()[:3]], year, today))
    if found:  # a calendar date beats "today" or "yesterday" in the same message
        return _only(found, today)
    if _DAY_OF_THE_ORDER.search(text):
        if _TODAY.search(text):
            found.add(today)
        if _DAY_BEFORE.search(text):
            found.add(today - timedelta(2))
        elif _YESTERDAY.search(text):
            found.add(today - timedelta(1))
    for m in _DAYS_AGO.finditer(text):
        found.add(today - timedelta(int(m.group(1))))
    for m in _DAY_ONLY.finditer(text):  # "10 tarikh": the most recent one
        last_month = today.replace(day=1) - timedelta(1)
        this = _make(today.year, today.month, int(m.group(1)))
        found.add(
            this if this and this <= today else _make(last_month.year, last_month.month, int(m.group(1)))
        )
    if not found and regional_month:  # "டிசம்பர் பத்தாம் தேதி": a date with its day in words
        return UNCLEAR

    return _only(found, today)


def _only(found: set[date | None], today: date) -> date | Literal["unclear"] | None:
    if not found:
        return None
    if len(found) > 1:
        return UNCLEAR
    (only,) = found
    return only if only is not None and only <= today else UNCLEAR


def _year(text: str | None) -> int | None:
    return None if text is None else int(text) + (2000 if len(text) == 2 else 0)


def read_amount(text: str, *, bare_number: bool = False) -> str | None:
    """Like `amount_rupees`, but UNCLEAR if amounts were named and none can be settled on.

    `bare_number` is for a question we know is about paying. It also accepts a message that is just a number,
    and a price written like "20000 ka phone".
    """
    text = to_digits(text)
    if bare_number and re.fullmatch(r"\s*\d[\d,]*\s*[.!।]?\s*", text):
        text = f"₹{text.strip(' .!।')}"
    elif bare_number and not any(p.search(text) for p in _AMOUNTS):
        text = _PRICE_OF.sub(r"₹\1", text)
    found: set[Decimal] = set()
    for pattern in _AMOUNTS:
        for m in pattern.finditer(text):
            try:
                value = Decimal(m.group(1).replace(",", "").rstrip(","))
            except InvalidOperation:
                continue
            found.add(value * 1000 if m.group(2) else value)
    if not found:
        return None
    if len(found) > 1:
        return UNCLEAR
    (only,) = found
    return format(only.normalize(), "f") if only > 0 else UNCLEAR


def _make(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _resolve(day: int, month: int, year: int | None, today: date) -> date | None:
    """A date without a year is the last one if that's within about six months, else the coming one."""
    if year is not None:
        return _make(year, month, day)
    this_year = _make(today.year, month, day)
    if this_year is not None and this_year <= today:
        recent = (today - this_year).days <= _LOOK_BACK_DAYS
        return this_year if recent else _make(today.year + 1, month, day)
    last_year = _make(today.year - 1, month, day)
    return last_year if last_year and (today - last_year).days <= _LOOK_BACK_DAYS else this_year
