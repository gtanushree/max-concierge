"""Max's fixed lines, and which language to use: Hinglish, English, Tamil, Telugu, Bengali or Marathi.

These need no Claude call: a hello, a question for a missing detail, a polite no, or the steps of filing a
claim, where the words have to be exact. Only the filing lines carry facts, put in by code.
"""

import re
from collections.abc import Iterable
from typing import Literal

from .indic import REGIONAL, Regional, could_be_marathi, words_of

Language = Literal["hinglish", "en"] | Regional

_DEVANAGARI = re.compile(r"[\u0900-\u097f]+")
_WORD = re.compile(r"[a-z']+")
# Common words that settle it. Words used in both are left out: "cashback", "order", "to", "thank you".
_HINGLISH = frozenset(
    "hai hain hoon hua hui tha thi the ka ki ke ko se mein nahi nahin nhi kya kaise kab kahan kyun kyu kaun "
    "kitna kitne mera meri mere mujhe aap tum bhai yaar aur ya par pe karo karna karu karun kiya gaya aaya "
    "aya mila milega dikha raha rahi wala abhi tak kal aaj bata batao loon lun chahiye accha acha theek thik "
    "haan shukriya dhanyavad namaste kuch sab agar toh sabse sasta paisa".split()
) - {"the"}
_ENGLISH = frozenset(
    "the my is are was were what how when where why which who i i'm i've did does do not didn't doesn't "
    "don't haven't hasn't have has should can could would it this that and or for from with on yet still "
    "best better will at if any there".split()
) - {"do"}


def language_of(messages: Iterable[str], default: Language = "hinglish") -> Language:
    """The language to answer in, from the newest message that settles it."""
    messages = list(messages)
    for i, message in enumerate(messages):
        words = _WORD.findall(message.lower())
        counts: dict[Language, int] = {language: words_of(language, message) for language in REGIONAL}
        # On a call, an English sentence can arrive with just the store's name in Hindi letters.
        devanagari = 0 if counts["mr"] else len(_DEVANAGARI.findall(message))
        counts["hinglish"] = sum(w in _HINGLISH for w in words) + devanagari
        counts["en"] = sum(w in _ENGLISH for w in words)
        best = max(counts, key=lambda language: counts[language])  # on a tie, the one added first
        if not counts[best]:
            continue
        if best == "hinglish" and could_be_marathi(message):  # "हो" in a Marathi chat
            return "mr" if language_of(messages[i + 1 :], default) == "mr" else "hinglish"
        return best
    return default


LineName = Literal[
    "greeting",
    "thanks",
    "off_topic",
    "ask_store",
    "ask_date",
    "ask_amount",
    "ask_item",
    "other_store",
    "check_failed",
    "ask_to_file",
    "filed",
    "not_filed",
    "yes_or_no",
    "cannot_file",
]

LINES: dict[LineName, dict[Language, str]] = {
    "greeting": {
        "hinglish": "Hi! Main Max hoon. Cashback missing hai, ya best payment option dekhna hai?",
        "en": "Hi, I'm Max. Is some cashback missing, or shall we find the best way to pay?",
        "ta": "வணக்கம்! நான் Max. Cashback வரலையா, இல்ல எப்படி pay பண்ணா லாபம்னு பார்க்கணுமா?",
        "te": "నమస్తే! నేను Max. Cashback రాలేదా, లేక ఎలా pay చేస్తే లాభమో చూడాలా?",
        "bn": "নমস্কার! আমি Max. Cashback আসেনি, নাকি কীভাবে pay করলে লাভ সেটা দেখব?",
        "mr": "नमस्कार! मी Max. Cashback आला नाही का, की कसं pay केलं तर फायदा हे बघायचं आहे?",
    },
    "thanks": {
        "hinglish": "Badhiya! Kuch aur check karna ho to bata dena.",
        "en": "Great! Tell me if there's anything else to check.",
        "ta": "நல்லது! வேற ஏதாவது check பண்ணணும்னா சொல்லுங்க.",
        "te": "మంచిది! ఇంకేమైనా check చేయాలంటే చెప్పండి.",
        "bn": "দারুণ! আর কিছু check করতে হলে বলবেন।",
        "mr": "छान! अजून काही check करायचं असेल तर सांगा.",
    },
    "off_topic": {
        "hinglish": (
            "Ismein main help nahi kar sakta. Main missing cashback, payment options aur "
            "store ke cashback rules check karta hoon."
        ),
        "en": "I can't help with that one. I check missing cashback, ways to pay and stores' cashback rules.",
        "ta": "இதுல என்னால உதவ முடியாது. வராத cashback, payment options, store-களோட cashback rules, இதெல்லாம் நான் check பண்ணுவேன்.",
        "te": "ఇందులో నేను సహాయం చేయలేను. రాని cashback, payment options, store ల cashback rules నేను check చేస్తాను.",
        "bn": "এটাতে আমি সাহায্য করতে পারব না। না আসা cashback, payment options আর store-এর cashback rules আমি check করি।",
        "mr": "यात मी मदत करू शकत नाही. न आलेला cashback, payment options आणि store चे cashback rules मी check करतो.",
    },
    "ask_store": {
        "hinglish": "Kaunse store ka order hai?",
        "en": "Which store was it?",
        "ta": "எந்த store-ல order பண்ணீங்க?",
        "te": "ఏ store లో order చేశారు?",
        "bn": "কোন store থেকে order করেছিলেন?",
        "mr": "कोणत्या store मधून order केली होती?",
    },
    "ask_date": {
        "hinglish": "Order kis date ko kiya tha?",
        "en": "What date did you place the order?",
        "ta": "எந்த தேதியில order பண்ணீங்க?",
        "te": "ఏ తేదీన order చేశారు?",
        "bn": "কোন তারিখে order করেছিলেন?",
        "mr": "कोणत्या तारखेला order केली होती?",
    },
    "ask_amount": {
        "hinglish": "Order kitne rupaye ka hai?",
        "en": "How much is the order, in rupees?",
        "ta": "Order எத்தனை ரூபாய்?",
        "te": "Order ఎన్ని రూపాయలు?",
        "bn": "Order কত টাকার?",
        "mr": "Order किती रुपयांची आहे?",
    },
    "ask_item": {
        "hinglish": "Kya khareed rahe ho? Kapde, beauty, electronics? Cashback usi pe depend karta hai.",
        "en": "What are you buying? Clothes, beauty, electronics? The cashback depends on it.",
        "ta": "என்ன வாங்குறீங்க? துணி, beauty, electronics? Cashback அதைப் பொறுத்தது.",
        "te": "ఏం కొంటున్నారు? బట్టలు, beauty, electronics? Cashback దాని మీద ఆధారపడి ఉంటుంది.",
        "bn": "কী কিনছেন? জামাকাপড়, beauty, electronics? Cashback সেটার ওপর নির্ভর করে।",
        "mr": "काय विकत घेत आहात? कपडे, beauty, electronics? Cashback त्यावर अवलंबून आहे.",
    },
    "other_store": {
        "hinglish": (
            "Us store ke rules mere paas nahi hain, to guess nahi karunga. Main Flipkart, Myntra, Ajio, "
            "Nykaa, Tata Cliq, Croma, FirstCry aur boAt check kar sakta hoon."
        ),
        "en": (
            "I don't have that store's rules, so I won't guess. I can check Flipkart, Myntra, Ajio, Nykaa, "
            "Tata Cliq, Croma, FirstCry and boAt."
        ),
        "ta": "அந்த store-ஓட rules என்கிட்ட இல்ல, அதனால guess பண்ண மாட்டேன். நான் check பண்றது Flipkart, Myntra, Ajio, Nykaa, Tata Cliq, Croma, FirstCry, boAt.",
        "te": "ఆ store rules నా దగ్గర లేవు, అందుకే guess చేయను. నేను check చేయగలిగేవి Flipkart, Myntra, Ajio, Nykaa, Tata Cliq, Croma, FirstCry, boAt.",
        "bn": "ওই store-এর rules আমার কাছে নেই, তাই guess করব না। আমি check করতে পারি Flipkart, Myntra, Ajio, Nykaa, Tata Cliq, Croma, FirstCry, boAt।",
        "mr": "त्या store चे rules माझ्याकडे नाहीत, म्हणून guess करणार नाही. मी check करू शकतो: Flipkart, Myntra, Ajio, Nykaa, Tata Cliq, Croma, FirstCry, boAt.",
    },
    "check_failed": {
        "hinglish": "Sorry, is jawab ke numbers confirm nahi hue, isliye guess nahi karunga. Dobara poochho?",
        "en": "Sorry, I couldn't confirm the numbers in my answer, so I won't guess. Could you ask again?",
        "ta": "Sorry, இந்த பதில்ல இருக்குற numbers confirm ஆகல, அதனால guess பண்ண மாட்டேன். மறுபடி கேட்கிறீங்களா?",
        "te": "Sorry, ఈ సమాధానంలోని numbers confirm కాలేదు, అందుకే guess చేయను. మళ్ళీ అడుగుతారా?",
        "bn": "Sorry, এই উত্তরের numbers confirm করা যায়নি, তাই guess করব না। আবার জিজ্ঞেস করবেন?",
        "mr": "Sorry, या उत्तरातले numbers confirm झाले नाहीत, म्हणून guess करणार नाही. पुन्हा विचाराल का?",
    },
    "ask_to_file": {
        "hinglish": "{store} order, {amount}, {date} ko kiya tha. Iska missing cashback claim file kar doon?",
        "en": "That's your {store} order of {amount} from {date}. Shall I file the missing cashback claim?",
        "ta": "{store} order, {amount}, {date} அன்னைக்கு பண்ணது. இதுக்கு missing cashback claim file பண்ணட்டுமா?",
        "te": "{store} order, {amount}, {date} న చేసింది. దీనికి missing cashback claim file చేయమంటారా?",
        "bn": "{store} order, {amount}, {date} তারিখের। এটার missing cashback claim file করে দেব?",
        "mr": "{store} order, {amount}, {date} ची. याचा missing cashback claim file करू का?",
    },
    "filed": {
        "hinglish": "Ho gaya. Aapke {store} order ka claim file ho gaya hai, My Claims mein dikh jayega.",
        "en": "Done. The claim for your {store} order is filed. You'll see it in My Claims.",
        "ta": "முடிஞ்சது. உங்க {store} order-க்கு claim file பண்ணிட்டேன், My Claims-ல பார்க்கலாம்.",
        "te": "అయిపోయింది. మీ {store} order కి claim file చేశాను, My Claims లో కనిపిస్తుంది.",
        "bn": "হয়ে গেছে। আপনার {store} order-এর claim file করে দিয়েছি, My Claims-এ দেখতে পাবেন।",
        "mr": "झालं. तुमच्या {store} order चा claim file केला आहे, My Claims मध्ये दिसेल.",
    },
    "not_filed": {
        "hinglish": "Theek hai, maine kuch file nahi kiya.",
        "en": "Okay, I haven't filed anything.",
        "ta": "சரி, நான் எதுவும் file பண்ணல.",
        "te": "సరే, నేను ఏమీ file చేయలేదు.",
        "bn": "ঠিক আছে, আমি কিছু file করিনি।",
        "mr": "ठीक आहे, मी काही file केलं नाही.",
    },
    "yes_or_no": {
        "hinglish": "Pehle confirm kar lun: claim file karna hai to haan boliye, warna nahi.",
        "en": "Just to be sure: say yes and I'll file the claim, or no and I won't.",
        "ta": "ஒரு தடவை confirm பண்ணிக்கிறேன்: claim file பண்ண ஆமான்னு சொல்லுங்க, வேண்டாம்னா வேண்டாம்னு சொல்லுங்க.",
        "te": "ఒకసారి confirm చేసుకుంటాను: claim file చేయాలంటే అవును అనండి, వద్దంటే వద్దు అనండి.",
        "bn": "একবার confirm করে নিই: claim file করতে হলে হ্যাঁ বলুন, না হলে না বলুন।",
        "mr": "एकदा confirm करतो: claim file करायचा असेल तर हो म्हणा, नको असेल तर नको म्हणा.",
    },
    "cannot_file": {
        "hinglish": "Ye claim abhi file nahi ho sakta. My Claims mein order ki status dekh lijiye.",
        "en": "That claim can't be filed right now. Please check the order in My Claims.",
        "ta": "இந்த claim-ஐ இப்போ file பண்ண முடியாது. My Claims-ல order status பாருங்க.",
        "te": "ఈ claim ఇప్పుడు file చేయడం కుదరదు. My Claims లో order status చూడండి.",
        "bn": "এই claim এখন file করা যাবে না। My Claims-এ order-এর status দেখে নিন।",
        "mr": "हा claim आत्ता file करता येणार नाही. My Claims मध्ये order चं status बघा.",
    },
}
