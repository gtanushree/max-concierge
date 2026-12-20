"""The last check before a reply is shown: its numbers, its language, and the sample-data label."""

import unicodedata
from collections.abc import Iterable

from .guard import has_notes, other_script, unverified_numbers
from .indic import REGIONAL, SCRIPT
from .lines import Language, language_of
from .prompts import LANGUAGE_NAMES

SAMPLE_TOOLS = ("compare_payment_options", "choose_card")
SAMPLE_NOTE: dict[Language, str] = {
    "hinglish": "Ye sample data hai.",
    "en": "This is sample data.",
    "ta": "இது sample data.",
    "te": "ఇది sample data.",
    "bn": "এটা sample data।",
    "mr": "हा sample data आहे.",
}


def problems_in(text: str, sources: Iterable[str], language: Language) -> list[str]:
    """What stops this reply from being shown, in words Claude can act on."""
    problems = []
    if bad := unverified_numbers(text, sources):
        problems.append(
            "it mentions numbers that no tool returned and the user didn't say: "
            f"{', '.join(bad)}. Use only numbers from tool results or the user's words"
        )
    own_script = language not in REGIONAL or any(
        unicodedata.name(c, "").startswith(SCRIPT[language]) for c in text
    )
    if other_script(text, language) or not own_script or language_of([text], language) != language:
        problems.append(f"it isn't in {LANGUAGE_NAMES[language]}")
    if has_notes(text):
        problems.append("write only the words the user should read, as one paragraph, with no notes")
    return problems


def label_samples(text: str, tools_used: Iterable[str], language: Language) -> str:
    """Said by code, because on a call there is no card to show the label."""
    compared = any(name in SAMPLE_TOOLS for name in tools_used)
    return f"{text} {SAMPLE_NOTE[language]}" if compared and "sample" not in text.lower() else text
