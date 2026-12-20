"""Did the user just say yes? Decided by code, because a yes files a claim and stores take only one.

A yes is a message made up of nothing but yes words and fillers. "Haan, but amount galat hai" isn't one.
"""

import re
from typing import Literal

_YES = frozenset(
    # English and Hinglish; "ha" and "haa" are how speech recognition writes a short "haan"
    "yes yeah yep yup sure okay ok haan han ha haa ji bilkul zaroor theek thik sahi correct "
    "confirm confirmed "
    "हाँ हां हा जी बिल्कुल बिलकुल ज़रूर जरूर ठीक सही ओके यस कन्फर्म "
    "ஆமா ஆமாம் ஆம் சரி ஓகே எஸ் aama aamaam seri sari "
    "అవును అవునండి సరే ఓకే ఎస్ avunu sare "
    "হ্যাঁ হ্যা হাঁ হা ঠিক ওকে ইয়েস hyan hya thik "
    "हो होय हं चालेल बरोबर ho hoy chalel".split()
)
# Asking for it again is also a yes: "file it", "kar do", "go ahead".
_DO_IT = re.compile(
    r"\b(?:go ahead|do it|file it|submit it|send it"
    r"|(?:file\s+)?(?:kar|kr) (?:do|dijiye|dena|dijiyega)|file karo)\b"
    r"|(?:कर|भेज) (?:दो|दीजिए|दीजिये|देना)|பண்ணுங்க|பண்ணிடுங்க|చేయండి|చేసేయండి"
    r"|করে (?:দিন|দাও|দেন)|(?<!\w)(?:करा|करून टाका|कर)(?!\w)",
    re.IGNORECASE,
)
_NO = frozenset(
    "no nope nah nahi nahin nhi mat don't dont not never cancel stop ruko ruk wait later baad "
    "नहीं नही ना मत रुको रुकिए बाद "
    "வேண்டாம் வேணாம் இல்ல இல்லை நோ vendam venam illa "
    "వద్దు కాదు నో లేదు vaddu kaadu "
    "না নো থাক na thak "
    "नको नाही नका नंतर थांबा nako".split()
)
_FILLER = frozenset(
    "please pls it the that this claim now my for me to i want you can just bhai yaar mera meri isko ise "
    "iska wala abhi hai hain hi toh aap file submit send kar do karo kr dijiye dena thanks max and go ahead "
    "है हैं हूं आप अभी मेरा इसे इसको क्लेम क्लैम फाइल फ़ाइल फाईल कर दो दीजिए दीजिये देना करो भाई प्लीज़ प्लीज और "
    "கிளைம் க்ளெய்ம் ஃபைல் பைல் பண்ணுங்க பண்ணிடுங்க பண்ணு எனக்கு எனக்காக அத அதை இப்போ ப்ளீஸ் "
    "క్లెయిమ్ క్లెయిన్ ఫైల్ చేయండి చేసేయండి నా నాకు కోసం నాకోసం అది ఇప్పుడు ప్లీజ్ దాన్ని "
    "ক্লেইম ক্লেইমটা ক্লেম ফাইল করে দিন দাও দেন করুন আমার জন্য ওটা এটা এখন প্লিজ টা "
    "क्लेम फाईल करा करून टाका तो हा माझा माझ्यासाठी आता चा".split()
)
_WORD = re.compile(r"[^\s.,!?।;:\"()|]+")


def read_answer(message: str) -> Literal["yes", "no", "unclear"]:
    text = message.lower().replace("\u2019", "'")
    words = _WORD.findall(text)
    if any(w in _NO for w in words):
        return "no"
    agrees = any(w in _YES for w in words) or bool(_DO_IT.search(text))
    if agrees and "?" not in text and all(w in _YES or w in _FILLER for w in words):
        return "yes"
    return "unclear"
