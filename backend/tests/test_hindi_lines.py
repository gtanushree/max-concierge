"""Spoken Hindi numbers and dates, and the choice of reply language."""

from datetime import date

import pytest

from app.concierge.guard import unverified_numbers
from app.concierge.hindi import NUMBERS, in_words, to_digits
from app.concierge.lines import language_of

from .reading import amount_rupees, order_date

TODAY = date(2026, 12, 19)


def test_the_number_list_is_complete() -> None:
    assert len(NUMBERS) == 100 and len(set(NUMBERS)) == 100


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Myntra का cashback नहीं आया. दस December को order किया था.", date(2026, 12, 10)),
        ("इक्कीस November को.", date(2026, 11, 21)),
        ("कल order किया था.", date(2026, 12, 18)),
        ("परसों", date(2026, 12, 17)),
        ("das tarikh ko", date(2026, 12, 10)),
        ("पच्चीस तारीख को", date(2026, 11, 25)),  # the 25th of this month hasn't come yet
        ("teen din pehle", date(2026, 12, 16)),
        ("दो तीन दिन पहले", None),  # two or three days: not one date
        ("file kar do December mein", None),
    ],
)
def test_spoken_dates(text: str, expected: date | None) -> None:
    assert order_date(text, TODAY) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Myntra पर चार हज़ार का order करना है", "4000"),
        ("पच्चीस सौ रुपए का order", "2500"),
        ("डेढ़ हज़ार", "1500"),
        ("साढ़े तीन हज़ार का", "3500"),
        ("char hazaar ka order", "4000"),
        ("4 hazaar", "4000"),
        ("दो लाख पचास हज़ार", "250000"),
        ("mujhe bata do", None),
    ],
)
def test_spoken_amounts(text: str, expected: str | None) -> None:
    assert amount_rupees(text) == expected


@pytest.mark.parametrize("n", [0, 7, 99, 100, 213, 4000, 4213, 250000, 10_500_000])
def test_words_read_back_as_the_same_number(n: int) -> None:
    assert to_digits(in_words(n) + " रुपये").split()[0].lstrip("₹") == str(n)


def test_number_words_cannot_slip_past_the_fact_check() -> None:
    assert unverified_numbers("Aapko do sau rupaye milenge", ["₹300"]) == ["200"]
    assert unverified_numbers("चार हज़ार का order", ["₹4,000"]) == []


@pytest.mark.parametrize(
    ("messages", "expected"),
    [
        (["My cashback has not come"], "en"),
        (["cashback nahi aaya"], "hinglish"),
        (["Myntra का cashback"], "hinglish"),
        (["4000", "what is the best way to pay?"], "en"),  # the number alone settles nothing
        (["hi"], "hinglish"),
        (["Thank you so much.", "cashback nahi aaya"], "hinglish"),  # thanks don't switch the language
        (["the order is from 10 Dec"], "en"),
    ],
)
def test_language(messages: list[str], expected: str) -> None:
    assert language_of(messages) == expected


def test_a_store_name_in_hindi_letters_does_not_make_an_english_sentence_hindi() -> None:
    assert language_of(["My टाटा Cliq order isn't showing as tracked in the app."]) == "en"
    assert language_of(["Nykaa पर चार हज़ार का order करना है"], default="en") == "hinglish"
