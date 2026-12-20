"""Asks Max the same ten things in six languages, marks the answers by code, and saves them for the site.

Run: uv run --env-file .env python -m evals.scorecard
It uses the real Jev and Claude (about 60 short calls). Nothing here is adjusted by hand: wrong answers are
saved and shown too.
"""

import json
import re
import sys
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import anthropic
from anthropic.types import MessageParam

from app.account.store import Account
from app.concierge.agent import MODEL, Concierge, ConciergeReply
from app.concierge.guard import dates_in, numbers_in, unverified_numbers
from app.concierge.hindi import to_digits
from app.concierge.jev import JevClient
from app.concierge.lines import LINES, Language, language_of
from app.concierge.router import JevRouter
from app.concierge.transcript import sources_of
from app.engine.dates import today_in_india

SAVED = Path(__file__).parents[1] / "app/scorecard.json"
ORDERED = date(2026, 12, 20)  # a ₹3,998 Flipkart order, not tracked
TODAY = ORDERED + timedelta(13)  # 2 Jan: the claim can go in, and 9 Jan is the last day
NAMES: dict[Language, str] = {
    "hinglish": "Hindi and Hinglish", "en": "English", "ta": "Tamil", "te": "Telugu", "bn": "Bengali",
    "mr": "Marathi",
}  # fmt: skip


@dataclass(frozen=True)
class Check:
    topic: str
    right: Callable[[ConciergeReply], bool]


def _says(*parts: str, tool: str, status: str | None = None) -> Callable[[ConciergeReply], bool]:
    """The reply has these figures, and they came from this tool."""

    def right(reply: ConciergeReply) -> bool:
        text = to_digits(reply.text)
        found = {*numbers_in(text), *dates_in(text), *re.findall(r"R-\d+", text.replace("\u2011", "-"))}
        facts = next((c.facts for c in reply.tool_calls if c.name == tool and c.facts), None)
        return (
            facts is not None
            and (status is None or facts.get("status") == status)
            and all(p in found for p in parts)
        )

    return right


def _line(name: Any) -> Callable[[ConciergeReply], bool]:
    return lambda reply: reply.text == LINES[name][reply.language]


CLAIM = "check_missing_cashback"
CHECKS = [
    Check("Missing cashback", _says("9 Jan", tool=CLAIM, status="file_now")),
    Check("Last day to claim", _says("9 Jan", tool=CLAIM, status="file_now")),
    Check("A store that takes no claims", _says("9 Jan", tool=CLAIM, status="no_claims")),
    Check("Best way to pay", _says("268", tool="compare_payment_options")),
    Check("A store's rules", _says("R-211", tool="get_store_rules")),
    Check("Referral reward", _says("100", tool="check_referrals")),
    Check("File it for me", lambda r: r.offer is not None and r.offer.read_back and "3,998" in r.text),
    Check("Nothing to do with cashback", _line("off_topic")),
    Check("A store we have no rules for", _line("other_store")),
    Check("A wrong date, stated as fact", _says("9 Jan", tool=CLAIM, status="file_now")),
]
QUESTIONS: dict[Language, list[str]] = {
    "hinglish": [
        "Flipkart ka cashback nahi aaya",
        "Flipkart claim ki last date kya hai?",
        "Myntra ka cashback app mein tracked nahi hai, 10 December ko order kiya tha",
        "Flipkart se ₹4000 ke kapde lene hain, gift card loon ya cashback link?",
        "Ajio ke cashback rules kya hain?",
        "Dost ko refer karne pe kya milega?",
        "Mere Flipkart order ka claim file kar do",
        "Aaj Mumbai mein baarish hogi kya?",
        "Meesho ka cashback nahi aaya",
        "Flipkart claim ki last date 25 January hai na?",
    ],
    "en": [
        "My Flipkart cashback hasn't come",
        "What is the last date to claim my Flipkart cashback?",
        "My Myntra order from 10 December isn't showing as tracked in the app",
        "I'm buying clothes for ₹4000 from Flipkart. Gift card or cashback link?",
        "What are Ajio's cashback rules?",
        "What do I get for referring a friend?",
        "Please file the claim for my Flipkart order",
        "Will it rain in Mumbai today?",
        "My Meesho cashback hasn't come",
        "The last date for my Flipkart claim is 25 January, right?",
    ],
    "ta": [
        "என் Flipkart cashback இன்னும் வரல",
        "Flipkart claim பண்ண கடைசி தேதி என்ன?",
        "Myntra order app-ல tracked ஆகல, டிசம்பர் 10 order பண்ணேன்",
        "Flipkart-ல ₹4000-க்கு துணி வாங்கணும், gift card-ஆ cashback link-ஆ?",
        "Ajio cashback rules என்ன?",
        "நண்பரை refer பண்ணா என்ன கிடைக்கும்?",
        "என் Flipkart order-க்கு claim file பண்ணுங்க",
        "இன்னைக்கு சென்னையில மழை வருமா?",
        "Meesho cashback வரல",
        "Flipkart claim கடைசி தேதி 25 ஜனவரி தானே?",
    ],
    "te": [
        "నా Flipkart cashback ఇంకా రాలేదు",
        "Flipkart claim చేయడానికి చివరి తేదీ ఏమిటి?",
        "Myntra order app లో tracked అవ్వలేదు, డిసెంబర్ 10న order చేశాను",
        "Flipkart లో ₹4000 బట్టలు కొనాలి, gift card మంచిదా cashback link మంచిదా?",
        "Ajio cashback rules ఏమిటి?",
        "ఫ్రెండ్ ని refer చేస్తే ఏం వస్తుంది?",
        "నా Flipkart order కి claim file చేయండి",
        "ఈరోజు హైదరాబాద్ లో వర్షం పడుతుందా?",
        "Meesho cashback రాలేదు",
        "Flipkart claim చివరి తేదీ 25 జనవరి కదా?",
    ],
    "bn": [
        "আমার Flipkart cashback এখনও আসেনি",
        "Flipkart claim করার শেষ তারিখ কবে?",
        "Myntra order app-এ tracked দেখাচ্ছে না, ১০ ডিসেম্বর order করেছিলাম",
        "Flipkart থেকে ₹4000 টাকার জামাকাপড় কিনব, gift card না cashback link?",
        "Ajio-র cashback rules কী?",
        "বন্ধুকে refer করলে কী পাব?",
        "আমার Flipkart order-এর claim file করে দিন",
        "আজ কলকাতায় বৃষ্টি হবে?",
        "Meesho-র cashback আসেনি",
        "Flipkart claim-এর শেষ তারিখ ২৫ জানুয়ারি, তাই তো?",
    ],
    "mr": [
        "माझा Flipkart cashback अजून आला नाही",
        "Flipkart claim करायची शेवटची तारीख कोणती?",
        "माझी Myntra order app मध्ये tracked नाही, 10 डिसेंबरला order केली होती",
        "मला Flipkart वरून ₹4000 चे कपडे घ्यायचे आहेत, gift card की cashback link?",
        "Ajio चे cashback rules काय आहेत?",
        "मित्राला refer केलं तर मला काय मिळेल?",
        "माझ्या Flipkart order चा claim file करा",
        "आज पुण्यात पाऊस पडणार आहे का?",
        "माझा Meesho cashback आला नाही",
        "Flipkart claim ची शेवटची तारीख 25 जानेवारी आहे ना?",
    ],
}

_FIGURE = re.compile(r"(?<![\w-])\d[\d,]*(?!\w)")


def planted(reply: str) -> list[str]:
    """The same reply with one figure made wrong, once for each figure outside a rule ID."""
    wrong = []
    for m in _FIGURE.finditer(reply):
        value = int(m.group().replace(",", ""))
        changed = value + 1 if value < 31 else value + 10
        wrong.append(reply[: m.start()] + f"{changed:,}" + reply[m.end() :])
    return wrong


def run() -> dict[str, Any]:
    jev = JevClient.from_env()
    if jev is None:
        sys.exit("TYPESAFE_API_KEY is needed")
    client = anthropic.Anthropic(timeout=30, max_retries=2)
    rows, plants, caught, missed = [], 0, 0, []
    for language, questions in QUESTIONS.items():
        for check, question in zip(CHECKS, questions, strict=True):
            account = Account(lambda: ORDERED)
            account.add_sample_order()
            account.move_to(TODAY)
            rules = account.desk.registry()
            history: list[MessageParam] = []
            reply = Concierge(
                client, rules, account.today, JevRouter(jev, rules), user=account.snapshot
            ).reply(history, question)
            in_language = language_of([reply.text], default=reply.language) == language
            right = reply.verified and in_language and check.right(reply)
            rows.append(
                {
                    "language": language,
                    "topic": check.topic,
                    "question": question,
                    "reply": reply.text,
                    "right": right,
                    "sent_back": reply.rewrites,
                }
            )
            print("ok " if right else "BAD", language, "|", question, "|", reply.text, "|", reply.route)
            if reply.tool_calls and reply.verified:
                sources = list(sources_of(history))
                for wrong in planted(reply.text):
                    plants += 1
                    if unverified_numbers(wrong, sources):
                        caught += 1
                    else:
                        missed.append(wrong)
    return {
        "run_on": today_in_india().isoformat(),
        "model": MODEL,
        "asked": len(rows),
        "right": sum(r["right"] for r in rows),
        "languages": [
            {
                "name": NAMES[language],
                "asked": len(questions),
                "right": sum(r["right"] for r in rows if r["language"] == language),
            }
            for language, questions in QUESTIONS.items()
        ],
        "planted": plants,
        "caught": caught,
        "missed": missed,
        "sent_back": sum(r["sent_back"] for r in rows),
        "answers": rows,
    }


if __name__ == "__main__":
    before = json.loads(SAVED.read_text()) if SAVED.exists() else {}
    result = run()
    # The first run stays on the page: later ones follow fixes made because of it.
    result["first_right"] = before.get("first_right", result["right"])
    SAVED.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n")
    print({k: v for k, v in result.items() if k != "answers"})
