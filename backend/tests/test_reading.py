"""Sentences a code review found Max misreading, and replies the fact check let through."""

from datetime import date
from types import SimpleNamespace
from typing import Any, cast

import anthropic
import pytest

from app.account.store import ProofSource, SavedOrder, Snapshot
from app.concierge.agent import Concierge
from app.concierge.guard import unverified_numbers
from app.concierge.tools import run_tool
from app.engine.rules import Registry
from app.engine.seed import SEED_RULES

from .reading import amount_rupees, order_date
from .test_jev_router import FakeJev, router

TODAY = date(2026, 12, 20)
JAN_3 = date(2027, 1, 3)


def saved(number: str, day: date, claimed_on: date | None = None) -> SavedOrder:
    source = ProofSource.EXTENSION
    return SavedOrder(number, "flipkart", number, 399_800, day, "fashion", source, claimed_on=claimed_on)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Flipkart ka claim aaj file karu kya?", None),
        ("should I file my Flipkart claim today?", None),
        ("maine aaj app check kiya, Flipkart ka cashback tracked nahi hai", None),
        ("claim kal file karu to chalega?", None),
        ("mera claim aaj bhejna hai kya?", None),
        ("20 Dec last day hai na?", None),
        ("what if I missed 20 Dec?", None),
        ("my last day to claim is 20 Dec?", None),
        ("15 Dec ko app check kiya, tracked nahi", None),
        ("10-11 din pehle Flipkart se order kiya tha, tracked nahi", None),
        ("24/7 support hai kya", None),
        ("10/12/25", date(2025, 12, 10)),
        ("10/12", date(2026, 12, 10)),
        ("kal Flipkart se shoes order kiye, order kiya tha app se", date(2026, 12, 19)),
        ("I ordered it yesterday", date(2026, 12, 19)),
        ("bought shoes from Flipkart today", TODAY),
        ("kal ka order hai", date(2026, 12, 19)),
        ("yesterday's order", date(2026, 12, 19)),
        ("kal hi", date(2026, 12, 19)),
        ("parso raat ko", date(2026, 12, 18)),
        ("3 din pehle", date(2026, 12, 17)),
        ("missed cashback, 10 Dec ka order", date(2026, 12, 10)),
    ],
)
def test_order_dates(text: str, expected: date | None) -> None:
    assert order_date(text, TODAY) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("chalis hazaar ka gift card, kaunsa card?", "40000"),
        ("bis hazaar", "20000"),
        ("saath hazaar", "60000"),
        ("pachaas hazaar", "50000"),
        ("assi hazaar", "80000"),
        ("twenty thousand ka gift card", "20000"),
        ("twenty five thousand", "25000"),
        ("five thousand rupees order", "5000"),
        ("4 hazaar 500 ka order", "4500"),
        ("1 lakh 20 hazaar ka phone", "120000"),
        ("सवा लाख", "125000"),
        ("पौने दो लाख", "175000"),
        ("sava do hazaar", "2250"),
        ("hazaar ka order", "1000"),
        ("gift card ke saath 4 hazaar ka order", "4000"),
        ("untalis hazaar ka phone", None),  # a number we don't know is never taken as 1,000
        ("4 hazaar 20 Dec ko", "4000"),
        ("4K TV 50000 ka", "50000"),
        ("4k ka order", "4000"),
    ],
)
def test_amounts(text: str, expected: str | None) -> None:
    assert amount_rupees(text, bare_number=True) == expected


def test_a_corrected_date_replaces_the_old_one() -> None:
    before = ["Flipkart cashback nahi aaya, 10 Dec ka order"]
    for correction in ("10 Dec nahi, 12 Nov ko kiya tha", "sorry 25 Dec"):
        r = router(FakeJev(store="flipkart")).route(correction, before, TODAY)
        assert r.kind == "fallback", correction  # Claude reads it; the old date is never reused


def test_a_corrected_amount_replaces_the_old_one() -> None:
    r = router(FakeJev(intent="payment_options")).route("₹4000 nahi, ₹6000", ["₹4000 ka order"], TODAY)
    assert r.kind == "fallback"


def test_one_stores_date_is_not_used_for_another() -> None:
    before = ["Myntra ka cashback nahi aaya, 5 Nov ka order"]
    ask = router(FakeJev(store="flipkart")).route("aur mere Flipkart order ka?", before, JAN_3)
    assert ask.line == "ask_date"
    user = Snapshot((saved("new", TODAY),))
    answer = router(FakeJev(store="flipkart")).route("aur mere Flipkart order ka?", before, JAN_3, user)
    assert answer.args["ordered_on"] == "saved"


def test_an_unclaimed_order_comes_before_a_claimed_one() -> None:
    user = Snapshot((saved("old", date(2026, 12, 1)), saved("new", TODAY, claimed_on=date(2027, 1, 2))))
    order = user.order_for("flipkart")
    assert order is not None and order.number == "old"


def test_an_up_to_rate_is_never_said_as_a_sure_amount() -> None:
    args = {"brand": "myntra", "order_amount_rupees": "4000", "item": "fashion"}
    assert "up to ₹80 cashback" in run_tool(Registry(SEED_RULES), TODAY, "compare_payment_options", args).text


@pytest.mark.parametrize(
    "reply",
    [
        "Your cashback will arrive within five days.",
        "You have two weeks left to claim, until 9 Jan.",
        "Cashback chalis din mein pakka aa jayega.",
        "Do hafte mein aa jayega.",
        "You get twenty percent cashback.",
        "Claim by the tenth of January.",
        "Claim by 10-Jan.",
        "Claim by 10/1.",
        "10 tarikh tak claim karo.",
        "Aapko untalis hazaar milenge.",
    ],
)
def test_made_up_facts_are_caught_however_they_are_written(reply: str) -> None:
    assert unverified_numbers(reply, ["Last day: 9 Jan. Before the 10th. (R-201) Order R-10"]) != []


@pytest.mark.parametrize(
    "reply",
    [
        "Claim by 9-Jan.",
        "9 tarikh tak claim kar do, din nikal raha hai.",
        "It takes thirty days to track.",
        "One may claim only once.",
        "Claim file kar do din khatam hone se pehle.",
    ],
)
def test_true_facts_are_not_rejected(reply: str) -> None:
    assert unverified_numbers(reply, ["Last day: 9 Jan. Tracks within 30 days."]) == []


@pytest.mark.parametrize("stop", ["refusal", "max_tokens", "end_turn"])
def test_an_unusable_answer_does_not_break_the_chat(stop: str) -> None:
    half = SimpleNamespace(type="tool_use", id="t1", name="x", input={})
    response = SimpleNamespace(stop_reason=stop, content=[half] if stop == "max_tokens" else [], model="m")
    client = SimpleNamespace(messages=SimpleNamespace(create=lambda **_: response))
    history: list[Any] = []
    max_ = Concierge(cast(anthropic.Anthropic, client), Registry(SEED_RULES), today=lambda: TODAY)
    reply = max_.reply(history, "hello there")
    assert reply.text and not reply.verified
    assert history[-1] == {"role": "assistant", "content": reply.text}
