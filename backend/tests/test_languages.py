"""Tamil, Telugu, Bengali and Marathi: detection, dates and amounts, the fact check and the voice."""

from datetime import date
from typing import get_args

import pytest

from app.concierge.extract import read_amount, read_order_date
from app.concierge.indic import REGIONAL
from app.concierge.lines import LINES, Language, language_of
from app.concierge.prompts import LANGUAGE_NAMES
from app.concierge.reply_check import SAMPLE_NOTE, problems_in
from app.voice.opener import FALLBACK
from app.voice.speech import speakable
from app.voice.worker import NONE_LEFT, RESUMED, TIME_UP, TROUBLE, VOICE_LANGUAGE

TODAY = date(2026, 12, 20)
ALL: tuple[Language, ...] = ("hinglish", "en", *REGIONAL)


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("என்னோட ஃபிளிப்கார்ட் கேஷ்பேக் இன்னும் வரல", "ta"),  # as Deepgram writes it
        ("நா Flipkart cashback வரல, last date என்ன?", "ta"),
        ("నా ఫ్లిప్కార్ట్ క్యాష్బ్యాక్ ఇంకా రాలేదు", "te"),
        ("আমার ফ্লিপকার্টের ক্যাশব্যাক এখনো আসেনি", "bn"),
        ("माझा फ्लिपकार्टचा कॅशबॅक अजून आला नाही", "mr"),
        ("आज पुण्यात पाऊस पडणार आहे का?", "mr"),
        ("मेरा फ्लिपकार्ट का कैशबैक अभी तक नहीं आया", "hinglish"),
        ("Flipkart cashback innum varala", "ta"),  # typed in Latin letters
        ("naa Flipkart cashback raledu", "te"),
        ("amar Flipkart cashback asheni", "bn"),
        ("majha Flipkart cashback aala nahi", "mr"),
        ("mera Flipkart cashback nahi aaya", "hinglish"),
        ("my Flipkart cashback hasn't come", "en"),
    ],
)
def test_the_language_is_told_from_one_message(message: str, expected: Language) -> None:
    assert language_of([message]) == expected


def test_a_short_answer_keeps_the_language_of_the_chat() -> None:
    assert language_of(["ok", "என் cashback வரல"]) == "ta"
    assert language_of(["हो", "माझा cashback आला नाही"]) == "mr"
    assert language_of(["हां", "mera cashback nahi aaya"]) == "hinglish"
    assert language_of(["Flipkart"], default="bn") == "bn"


@pytest.mark.parametrize(
    "message",
    [
        "டிசம்பர் 10 order பண்ணேன்",
        "10ஆம் தேதி டிசம்பரில்",
        "డిసెంబర్ 10న order చేశాను",
        "১০ ডিসেম্বরে order করেছি",
        "10 डिसेंबरला order केली",
    ],
)
def test_dates_are_read_in_every_script(message: str) -> None:
    assert read_order_date(message, TODAY) == date(2026, 12, 10)


def test_a_day_in_words_is_left_to_claude_not_skipped() -> None:
    assert read_order_date("டிசம்பர் பத்தாம் தேதி ஆர்டர் பண்ணேன்", TODAY) == "unclear"
    assert read_order_date("என் cashback வரல", TODAY) is None
    assert read_order_date("மேலும் சொல்லுங்க", TODAY) is None  # "more", not May


@pytest.mark.parametrize(
    "message",
    ["claim கடைசி தேதி 25 ஜனவரி தானே?", "చివరి తేదీ 25 జనవరి కదా?", "শেষ তারিখ ২৫ জানুয়ারি?", "शेवटची तारीख 25 जानेवारी?"],
)
def test_the_last_date_to_claim_is_not_an_order_date(message: str) -> None:
    assert read_order_date(message, TODAY) is None


def test_amounts_are_read_in_every_script() -> None:
    assert read_amount("4000 ரூபாய்க்கு order") == "4000"
    assert read_amount("৪০০০ টাকা") == "4000"
    assert read_amount("4,000 रुपयांची order") == "4000"


SOURCES = ["Last day to claim: 9 Jan. Order of ₹3,998 from 10 Dec."]


@pytest.mark.parametrize(
    ("reply", "language"),
    [
        ("இந்த order track ஆகல. 9 Jan-க்குள்ள claim பண்ணுங்க.", "ta"),
        ("ఈ order track కాలేదు. జనవరి 9 లోపు claim చేయండి.", "te"),
        ("এই order track হয়নি। ৯ জানুয়ারির মধ্যে claim করুন।", "bn"),
        ("ही order track झाली नाही. 9 Jan पर्यंत claim करा.", "mr"),
    ],
)
def test_a_true_reply_passes_the_check(reply: str, language: Language) -> None:
    assert problems_in(reply, SOURCES, language) == []


@pytest.mark.parametrize(
    ("reply", "language"),
    [
        ("10 Jan-க்குள்ள claim பண்ணுங்க.", "ta"),  # 10 and Jan are both there, 10 Jan isn't
        ("জানুয়ারি ১২ পর্যন্ত claim করুন।", "bn"),
        ("ఐదు రోజుల్లో cashback వస్తుంది.", "te"),  # "in five days", in words
        ("दहा दिवसांत cashback मिळेल.", "mr"),
        ("Order track nahi hua, 9 Jan tak claim karo.", "ta"),  # the wrong language
        ("ఈ order track కాలేదు.", "ta"),
        ("यह order track नहीं हुआ।", "mr"),  # Hindi
        ("ही order track झाली नाही.", "hinglish"),
    ],
)
def test_a_made_up_number_or_another_language_does_not(reply: str, language: Language) -> None:
    assert problems_in(reply, SOURCES, language)


def test_every_fixed_line_exists_in_every_language() -> None:
    assert set(get_args(get_args(Language)[0]) + get_args(get_args(Language)[1])) == set(ALL)
    for lines in (*LINES.values(), FALLBACK, RESUMED, TIME_UP, NONE_LEFT, TROUBLE):
        assert set(lines) == set(ALL)
    assert set(LANGUAGE_NAMES) == set(SAMPLE_NOTE) == set(VOICE_LANGUAGE) == set(ALL)


@pytest.mark.parametrize("name", list(LINES))
@pytest.mark.parametrize("language", ALL)
def test_fixed_lines_are_in_their_own_language(name: str, language: Language) -> None:
    line = LINES[name][language]  # type: ignore[index]
    assert language_of([line], default=language) == language


def test_the_voice_says_figures_in_words() -> None:
    assert speakable("9 Jan-க்குள்ள ₹3,998 claim பண்ணுங்க (R-201).", "ta") == (
        "nine January-க்குள்ள three thousand nine hundred ninety-eight rupees claim பண்ணுங்க."
    )
