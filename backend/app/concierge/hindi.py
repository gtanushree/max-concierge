"""Hindi and Hinglish number words, months and day words, to and from digits.

Speech recognition writes what it hears: "दस December", "चार हज़ार", "कल". People type "char hazaar" too.
`to_digits` turns those into the forms the date, amount and fact-check code already reads ("10 December",
"₹4000", "kal"). `in_words` goes the other way, for the voice.
"""

import re
import unicodedata
from decimal import Decimal

from .indic import to_latin

# 0 to 99; Hindi has a separate word for each.
NUMBERS = """
शून्य एक दो तीन चार पाँच छह सात आठ नौ दस ग्यारह बारह तेरह चौदह पंद्रह सोलह सत्रह अठारह उन्नीस बीस
इक्कीस बाईस तेईस चौबीस पच्चीस छब्बीस सत्ताईस अट्ठाईस उनतीस तीस इकतीस बत्तीस तैंतीस चौंतीस पैंतीस
छत्तीस सैंतीस अड़तीस उनतालीस चालीस इकतालीस बयालीस तैंतालीस चवालीस पैंतालीस छियालीस सैंतालीस अड़तालीस
उनचास पचास इक्यावन बावन तिरपन चौवन पचपन छप्पन सत्तावन अट्ठावन उनसठ साठ इकसठ बासठ तिरसठ चौंसठ पैंसठ
छियासठ सड़सठ अड़सठ उनहत्तर सत्तर इकहत्तर बहत्तर तिहत्तर चौहत्तर पचहत्तर छिहत्तर सतहत्तर अठहत्तर
उन्यासी अस्सी इक्यासी बयासी तिरासी चौरासी पचासी छियासी सत्तासी अट्ठासी नवासी नब्बे इक्यानवे बानवे
तिरानवे चौरानवे पचानवे छियानवे सत्तानवे अट्ठानवे निन्यानवे
""".split()

_LATIN = {
    "ek": 1, "do": 2, "teen": 3, "tin": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5, "chhe": 6,
    "che": 6, "saat": 7, "aath": 8, "nau": 9, "das": 10, "dus": 10, "gyarah": 11, "barah": 12, "terah": 13,
    "chaudah": 14, "pandrah": 15, "solah": 16, "satrah": 17, "atharah": 18, "unnis": 19, "bees": 20,
    "ikkis": 21, "bais": 22, "teis": 23, "chaubis": 24, "pachchis": 25, "pachees": 25, "chhabbis": 26,
    "sattais": 27, "atthais": 28, "untees": 29, "tees": 30, "ikatees": 31, "battees": 32, "battis": 32,
    "paintees": 35, "paintis": 35, "chhattis": 36, "chalis": 40, "chaalis": 40, "chalees": 40, "bayalis": 42,
    "paintalis": 45, "adtalis": 48, "pachas": 50, "pachaas": 50, "pachpan": 55, "chhappan": 56, "saath": 60,
    "sath": 60, "painsath": 65, "sattar": 70, "pachhattar": 75, "pichhattar": 75, "assi": 80, "pachasi": 85,
    "nabbe": 90, "pachanve": 95, "ninyanve": 99, "bis": 20, "tis": 30,
}  # fmt: skip
_ENGLISH = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
    "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
    "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
    "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
}  # fmt: skip
_SCALES = {
    "सौ": 100, "sau": 100, "हजार": 1000, "hazaar": 1000, "hazar": 1000, "hajar": 1000, "thousand": 1000,
    "hundred": 100,
    "लाख": 100_000, "lakh": 100_000, "lac": 100_000,
    "करोड": 10_000_000, "crore": 10_000_000, "karod": 10_000_000,
}  # fmt: skip
# Added to the number that follows: साढ़े तीन is 3.5, सवा दो is 2.25, पौने दो is 1.75. सवा लाख is 1.25 lakh.
_HALVES = {
    "साढे": Decimal("0.5"), "saadhe": Decimal("0.5"), "sadhe": Decimal("0.5"),
    "सवा": Decimal("0.25"), "sava": Decimal("0.25"), "sawa": Decimal("0.25"),
    "पौने": Decimal("-0.25"), "paune": Decimal("-0.25"),
}  # fmt: skip
# "Hazaar ka order" is 1,000, but after any other word it may be a number we don't know: "untalis hazaar".
_BEFORE_BARE_SCALE = frozenset(
    "ka ki ke se order rs of a the is for total worth sirf bas around about".split()
) | {""}
_FRACTIONS = {"डेढ": Decimal("1.5"), "dedh": Decimal("1.5"), "ढाई": Decimal("2.5"), "dhai": Decimal("2.5")}
_MONTHS = {
    "जनवरी": "Jan", "फरवरी": "Feb", "मार्च": "Mar", "अप्रैल": "Apr", "मई": "May", "जून": "Jun",
    "जुलाई": "Jul", "अगस्त": "Aug", "सितंबर": "Sep", "सितम्बर": "Sep", "अक्टूबर": "Oct", "अक्तूबर": "Oct",
    "नवंबर": "Nov", "नवम्बर": "Nov", "दिसंबर": "Dec", "दिसम्बर": "Dec",
}  # fmt: skip
_WORDS = {
    "कल": "kal", "परसों": "parso", "आज": "aaj", "तारीख": "tarikh", "दिन": "din", "पहले": "pehle",
    "रुपये": "rupees", "रुपए": "rupees", "रुपया": "rupees", "रूपये": "rupees",
}  # fmt: skip
_ENGLISH_MONTH = re.compile(
    r"(jan(uary)?|feb(ruary)?|mar(ch)?|apr(il)?|may|june?|july?|aug(ust)?|sept?(ember)?"
    r"|oct(ober)?|nov(ember)?|dec(ember)?)",
    re.IGNORECASE,
)
# "file kar do", "bata do": after these, "do" means "please do it", not two.
_VERB_BEFORE_DO = frozenset("kar kr karwa bata de dikha likh bhej rakh kara करवा कर बता".split())
_TOKEN = re.compile(r"(\s+)")
_PUNCTUATION = ".,!?।;:()\"'"


def _key(word: str) -> str:
    """One spelling for each word: no nukta, and चन्द्रबिन्दु written as अनुस्वार."""
    word = unicodedata.normalize("NFD", word.lower()).replace("\u093c", "").replace("\u0901", "\u0902")
    return unicodedata.normalize("NFC", word)


_NUMBER = {_key(w): n for n, w in enumerate(NUMBERS)} | {"छः": 6, "छे": 6} | _LATIN | _ENGLISH
_HINDI_WORDS = {_key(k): v for k, v in (_MONTHS | _WORDS).items()}


def to_digits(text: str) -> str:
    """Number words, months and day words in `text`, as digits and Latin words. The rest is kept."""
    text = to_latin(text)
    out: list[str] = []
    run: list[str] = []  # the number words being collected, with the spaces between them
    before = ""  # the word before the run

    def close(following: str) -> None:
        if not run:
            return
        trailing = run.pop() if run[-1].isspace() else ""
        value, scaled = _value([w for w in run if not w.isspace()])
        dated = bool(_ENGLISH_MONTH.fullmatch(following)) or following in ("tarikh", "rupees", "din")
        hindi = any("\u0900" <= c <= "\u097f" for c in run[0])
        if _key(run[0]) in _SCALES and before not in _BEFORE_BARE_SCALE:
            value = None
        if _key(run[0]) in _ENGLISH and _ENGLISH_MONTH.fullmatch(following):
            dated = False  # "one may claim"
        # Latin "do" is also "give" and "ek" is also "a", so alone they count only before a date or amount.
        if value is None or not (scaled or dated or hindi):
            out.extend(run)
        else:
            out.append(("₹" if scaled else "") + format(value.normalize(), "f"))
        out.append(trailing)
        run.clear()

    previous = ""
    tokens = _TOKEN.split(text)
    for i, token in enumerate(tokens):
        if token.isspace():
            (run if run else out).append(token)
            continue
        word = token.strip(_PUNCTUATION)
        key = _key(word)
        is_digit_before_scale = word.replace(",", "").isdecimal()
        # "kar do", and "ke saath", which is "with"
        other_word = (key == "do" and previous in _VERB_BEFORE_DO) or (
            key in ("saath", "sath") and previous == "ke"
        )
        if not run:
            before = previous
        previous = key
        if other_word:
            close("")
            out.append(token)
            continue
        if key in _NUMBER or key in _SCALES or key in _HALVES or key in _FRACTIONS:
            run.append(word)
            if token.endswith(tuple(_PUNCTUATION)):  # punctuation ends the number
                close("")
                out.append(token[len(token.rstrip(_PUNCTUATION)) :])
            continue
        if is_digit_before_scale and run and _key(_last(run)) in _SCALES:
            following = _key(tokens[i + 2].strip(_PUNCTUATION)) if i + 2 < len(tokens) else ""
            if len(word) == 3 or following in _SCALES:  # "4 hazaar 500", "1 lakh 20 hazaar"
                run.append(word)
                if token != word:
                    close("")
                    out.append(token[len(token.rstrip(_PUNCTUATION)) :])
                continue
        new = _HINDI_WORDS.get(key, word)
        close(new.lower())
        if is_digit_before_scale and token == word:  # "4 hazaar"
            before = ""
            run.append(word)
            continue
        out.append(token.replace(word, new, 1) if word else token)
    close("")
    return "".join(out)


def _last(run: list[str]) -> str:
    return next(w for w in reversed(run) if not w.isspace())


def _value(words: list[str]) -> tuple[Decimal | None, bool]:
    """(value, whether a hundred/thousand/lakh was said). None when it isn't one clear number."""
    total, current, scaled = Decimal(0), Decimal(0), False
    half = Decimal(0)
    open_number = False  # the last word was a plain number: another one means "two, three", not a sum
    for word in words:
        key = _key(word)
        if key in _HALVES:
            half = _HALVES[key]
            continue
        if key in _SCALES:
            scale = _SCALES[key]
            if half:  # "सवा लाख"; nobody says "साढ़े लाख"
                if half == Decimal("0.5"):
                    return None, False
                current, half = 1 + half, Decimal(0)
            amount = (current or Decimal(1)) * scale
            if scale == 100:
                current = amount
            else:
                total, current = total + amount, Decimal(0)
            scaled, open_number = True, False
            continue
        number = _FRACTIONS.get(key)
        if number is None:
            number = Decimal(word.replace(",", "")) if word.replace(",", "").isdecimal() else None
        if number is None:
            number = Decimal(_NUMBER[key])
        joins_tens = key in _ENGLISH and number < 10 and current % 100 >= 20 and current % 10 == 0
        if open_number and not joins_tens:
            return None, False  # "two, three"; "twenty five" is fine
        current, half, open_number = current + number + half, Decimal(0), True
    return (None, False) if half else (total + current, scaled)


_UNIT = (
    r"days?|weeks?|months?|years?|hours?|percent|per\s?cent"
    r"|din|dino|hafte|hafton|hafta|mahine|mahino|mahina|saal"
)
_COUNTED = re.compile(
    rf"(?:\b([a-z]+)\s+)?\b([a-z]+)[\s-]+(?:(?:business|working|more)\s+)?(?:{_UNIT})\b", re.IGNORECASE
)
_SCALE_WORD = re.compile(rf"\b(?:{'|'.join(k for k in _SCALES if k.isascii())})\b", re.IGNORECASE)


def counts_in_words(text: str) -> list[int]:
    """Counts of time or percent spelled out, which `to_digits` leaves alone: "within five days" gives 5."""
    found = []
    for m in _COUNTED.finditer(text.lower()):
        before, word = m.groups()
        if word in _NUMBER and not (word == "do" and before in _VERB_BEFORE_DO):
            found.append(_NUMBER[word])
    return found


def unread_scales(text: str) -> list[str]:
    """Words like "hazaar" still there after `to_digits`: an amount it couldn't read."""
    return [m.group().lower() for m in _SCALE_WORD.finditer(text)]


def in_words(number: int) -> str:
    """4000 -> 'चार हज़ार', in the Indian system, for the voice."""
    if number < 100:
        return NUMBERS[number]
    for size, name in ((10_000_000, "करोड़"), (100_000, "लाख"), (1000, "हज़ार"), (100, "सौ")):
        if number >= size:
            head, rest = divmod(number, size)
            return f"{in_words(head)} {name}" + (f" {in_words(rest)}" if rest else "")
    raise AssertionError(number)
