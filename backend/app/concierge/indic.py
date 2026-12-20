"""Tamil, Telugu, Bengali and Marathi: which one a message is in, and its dates and amounts in Latin form.

Hindi has its own module, because people also write it in Latin letters and say numbers in words.
"""

import re
from typing import Literal, get_args

Regional = Literal["ta", "te", "bn", "mr"]
REGIONAL: tuple[Regional, ...] = get_args(Regional)

# How Unicode names each script's letters.
SCRIPT: dict[str, str] = {"ta": "TAMIL", "te": "TELUGU", "bn": "BENGALI", "mr": "DEVANAGARI"}
_LETTERS = {"ta": "\u0b80-\u0bff", "te": "\u0c00-\u0c7f", "bn": "\u0980-\u09ff"}
_WORDS_IN = {language: re.compile(f"[{letters}]+") for language, letters in _LETTERS.items()}
_INDIC = "\u0900-\u0963\u0966-\u0dff"  # without the full stop, "।"

_DEVANAGARI = re.compile(r"[\u0900-\u0963\u0966-\u097f]+")
# Marathi and Hindi share an alphabet, so words tell them apart. Words used in both are left out.
_MARATHI = frozenset(
    "आहे आहेत आहात नाही नाहीये नाहीत माझा माझी माझे माझं माझ्या माझ्यासाठी मला मी तुम्ही तुमचा तुमची तुमचे तुमचं "
    "तुमच्या कधी कसे कसं कशी काय कुठे किती कोणता कोणती कोणत्या केली केला केले केलं केलेली होती होते होतं आला "
    "आली आले आलं झाला झाली झाले झालं मिळेल मिळाला मिळाले मिळणार पाहिजे हवा हवी करा करू करायचा करायची सांगा "
    "बघा आणि किंवा अजून अजूनही शेवटची शेवटचा तारीख तारखेला म्हणून साठी पर्यंत मध्ये चा ची चे च्या".split()
) - {"काय", "होते", "आले", "आली", "मी", "तारीख"}
_HINDI = frozenset(
    "है हैं हूं हूँ था थी थे नहीं मेरा मेरी मेरे मुझे क्या कब कहां कहाँ कैसे कितना से को के में पर ने और गया "
    "आया किया हुआ रहा रही लिए अभी तक करो दो कर".split()
)

# The same languages typed in Latin letters. Only words that mean nothing in English or Hinglish.
_TYPED: dict[Regional, frozenset[str]] = {
    "ta": frozenset(
        "enna ennoda enoda en naan eppo eppadi epdi illa illai varala varalai varalaiye vandhuchu vanthuchu "
        "varum pannen panninen pannunga panna pannitten pannalam irukku iruku inga venum vendum sollunga "
        "aama amma evlo evvalavu enga innum ippo kidaikkum".split()
    ),
    "te": frozenset(
        "naa naaku naku raledu raaledu ledu vastundi vasthundi eppudu ela enti emiti ekkada chesanu chesa "
        "cheyandi cheyali cheppandi avunu kaadu kadu kavali inka entha undi unnaya ikkada meeru nenu".split()
    ),
    "bn": frozenset(
        "amar ami amake apni apnar kobe kothay koto kemon keno asheni aseni asheni ashbe asbe pabo paini "
        "korechi korechilam korlam korbo korte korun koren hoyni hobe bolun ekhono ekhon "
        "theke jonno dao".split()
    ),
    "mr": frozenset(
        "majha maza majhi mazi majhe maze majhya mazya mala kadhi nahiye aahe ahe aala alaa aali jhala "
        "zala keli kelela kuthe kiti kasa milel milnar sanga aani pahije shevatchi ajun tumhi".split()
    ),
}
_LATIN_WORD = re.compile(r"[a-z']+")


def words_of(language: Regional, message: str) -> int:
    """How many words of the message belong to this language."""
    typed = sum(w in _TYPED[language] for w in _LATIN_WORD.findall(message.lower()))
    if language == "mr":
        words = _DEVANAGARI.findall(message)
        marathi, hindi = (sum(w in known for w in words) for known in (_MARATHI, _HINDI))
        return typed + (len(words) if marathi > hindi else 0)
    return typed + len(_WORDS_IN[language].findall(message))


def could_be_marathi(message: str) -> bool:
    """Devanagari that isn't clearly Hindi, such as a bare "हो"."""
    words = _DEVANAGARI.findall(message)
    return bool(words) and not any(w in _HINDI for w in words)


# --- dates and amounts ------------------------------------------------------------------------------------

_ASCII_DIGITS = {zero + n: str(n) for zero in (0x0966, 0x09E6, 0x0BE6, 0x0C66) for n in range(10)}
# The start of each month's name; endings are added to it ("டிசம்பரில்", "ডিসেম্বরের", "डिसेंबरला").
_MONTHS = {
    "Jan": "ஜனவரி ஜன జనవరి জানুয়ারি জানুয়ারী जानेवारी",
    "Feb": "பிப்ரவரி ஃபிப்ரவரி ఫిబ్రవరి ফেব্রুয়ারি ফেব্রুয়ারী फेब्रुवारी",
    "Mar": "மார்ச் మార్చి మార్చ్ মার্চ",
    "Apr": "ஏப்ரல் ఏప్రిల్ এপ্রিল एप्रिल",
    "Jun": "ஜூன் జూన్ জুন",
    "Jul": "ஜூலை జూలై జులై জুলাই जुलै",
    "Aug": "ஆகஸ்ட் ஆகஸ்டு ఆగస్టు ఆగస్ట్ আগস্ট অগস্ট ऑगस्ट",
    "Sep": "செப்டம்பர் సెప్టెంబర్ సెప్టెంబరు সেপ্টেম্বর सप्टेंबर",
    "Oct": "அக்டோபர் అక్టోబర్ అక్టోబరు অক্টোবর ऑक्टोबर",
    "Nov": "நவம்பர் నవంబర్ నవంబరు নভেম্বর नोव्हेंबर",
    "Dec": "டிசம்பர் డిసెంబర్ డిసెంబరు ডিসেম্বর डिसेंबर",
}


def _stem(word: str) -> str:
    """Without a closing virama, which is replaced when an ending is added: டிசம்பர் becomes டிசம்பரில்."""
    return word.rstrip("\u0bcd\u0c4d\u09cd\u094d")


_MONTH_OF = {_stem(w): month for month, words in _MONTHS.items() for w in words.split()}
_MONTH = re.compile(
    rf"(?<![{_INDIC}])({'|'.join(sorted(map(re.escape, _MONTH_OF), key=len, reverse=True))})[{_INDIC}]*"
)
# May is too short to trust alone: "மே" also starts "மேலும்" (more). It counts only beside a day.
_MAY = r"(?:மே|మే|মে|मे)"
_DAY_MAY = re.compile(rf"(\d{{1,2}})\s+{_MAY}(?![{_INDIC}])")
_MAY_DAY = re.compile(rf"(?<![{_INDIC}]){_MAY}\s+(?=\d)")
# "10ஆம் தேதி", "10వ తేదీ", "10 তারিখ", "10 तारखेला": the 10th.
_DATE_WORD = re.compile(
    rf"(\d{{1,2}})\s*-?\s*(?:[{_INDIC}]{{1,4}}\s+)?(?:தேதி|తేదీ|తేది|তারিখ|तारख|तारीख)[{_INDIC}]*"
)
_RUPEES = re.compile(rf"(?<![{_INDIC}])(?:ரூபா|ரூ|రూపా|రూ|টাকা|রুপি|रुपय)[{_INDIC}]*")
_JOINED = re.compile(rf"(?<=\d)(?=[{_INDIC}])")  # "10ல்"


def to_latin(text: str) -> str:
    """Digits, months, "tarikh" and "rupees" as the date, amount and fact checks read them."""
    text = _JOINED.sub(" ", text.translate(_ASCII_DIGITS))
    text = _DATE_WORD.sub(r"\1 tarikh ", text)
    text = _MONTH.sub(lambda m: _MONTH_OF[m.group(1)], text)
    text = _MAY_DAY.sub("May ", _DAY_MAY.sub(r"\1 May", text))
    return _RUPEES.sub("rupees", text)


_ANY_MONTH = re.compile(r"\b(?:jan|feb|mar|apr|may|june?|july?|aug|sept?|oct|nov|dec)[a-z]*\b", re.IGNORECASE)


# "கடைசி தேதி 25 Jan": the last date to claim, not the day of the order.
_LAST_DATE = re.compile(rf"(?<![{_INDIC}])(?:கடைசி|இறுதி|చివరి|ఆఖరి|শেষ|शेवट|अंतिम)")


def asks_about_last_date(text: str) -> bool:
    return bool(_LAST_DATE.search(text))


# Spoken Tamil for "hasn't tracked". Jev took "tracked ஆகல" for "is tracked",
# which would cost the user the claim.
_NOT_TRACKED = re.compile(
    r"(?:track(?:ed|ing)?|ட்ராக்\S*)(?:-?\S{1,3})?\s+(?:இன்னும்\s+)?(?:ஆகல|ஆகவே|ஆகலை|ஆகவில்லை|காட்டல|காட்டலை|காட்டவில்லை|இல்ல)",
    re.IGNORECASE,
)


def says_not_tracked(text: str) -> bool:
    return bool(_NOT_TRACKED.search(text))


def names_a_month(text: str) -> bool:
    """A message in one of these languages that names a month, though perhaps with the day in words."""
    ours = any(words_of(language, text) for language in REGIONAL)
    return ours and bool(_ANY_MONTH.search(to_latin(text)))


# Two and up; "one" is also "a". Tamil and Telugu join endings to the word, so those match by how they start.
_SPELLED = re.compile(
    rf"(?<![{_INDIC}])(?:"
    rf"(?:இரண்ட|மூன்ற|நான்கு|ஐந்த|ஆறு|ஏழு|எட்டு|எட்டா|ஒன்பத|பத்து|பத்தா|பதின|இருபத|முப்பத|நாற்பத|ஐம்பத|நூற|நூறு|ஆயிர|லட்ச"
    rf"|రెండు|మూడు|నాలుగ|ఐదు|ఆరు|ఏడు|ఎనిమిద|తొమ్మిద|పది|పదకొ|పదమూ|పద్నా|పదహా|పన్నెం|ఇరవై|ముప్పై|నలభై|యాభై|వందల|వెయ్యి|వేల|లక్ష)"
    rf"[{_INDIC}]*"
    rf"|(?:দুই|তিন|চার|পাঁচ|ছয়|সাত|আট|দশ|এগারো|বারো|পনেরো|কুড়ি|ত্রিশ|তিরিশ|একশ|হাজার|লাখ)(?:টি|টা|টে|ই|শ|শো)?"
    rf"|(?:दोन|पाच|सहा|नऊ|दहा|अकरा|बारा|पंधरा|वीस|शंभर)(?:व्या|वी|वा|शे)?"
    rf")(?![{_INDIC}])"
)


def spelled_numbers(text: str) -> list[str]:
    """Number words in these languages. The fact check reads digits, so a reply has to use those."""
    return _SPELLED.findall(text)
