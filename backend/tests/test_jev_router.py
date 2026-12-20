"""Jev client, value parser and router. A fake Jev and a mock HTTP transport: no network, no cost."""

import json
from datetime import date
from typing import Any, cast

import httpx2 as httpx
import pytest

from app.account.store import Account, ProofSource, SavedOrder, Snapshot
from app.concierge.intents import INTENTS, ITEM_OPTIONS, TRACKED
from app.concierge.jev import API_URL, JevClient, JevError, parse_choice
from app.concierge.router import JevRouter
from app.engine.rules import Registry
from app.engine.seed import SEED_RULES, STORES

from .reading import amount_rupees, order_date

TODAY = date(2026, 12, 22)

# --- client -----------------------------------------------------------------------------------------


def client_with(handler: Any) -> JevClient:
    return JevClient("test-key", http=httpx.Client(transport=httpx.MockTransport(handler)))


def test_client_sends_the_documented_request() -> None:
    seen: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers["authorization"]
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"answers": {"q": {"type": "noul", "noul": 0.9}}})

    answers = client_with(handler).ask("state", {"q": {"type": "noul", "instructions": "x"}})
    assert answers == {"q": {"type": "noul", "noul": 0.9}}
    assert seen["url"] == API_URL
    assert seen["auth"] == "Bearer test-key"
    assert seen["body"] == {
        "state": "state",
        "model": "jev-latest",
        "questions": {"q": {"type": "noul", "instructions": "x"}},
    }


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(500, json={"error": "boom"}),
        httpx.Response(401, json={"error": "bad key"}),
        httpx.Response(200, text="not json"),
        httpx.Response(200, json={"nope": {}}),
        httpx.Response(200, json={"answers": {}}),  # an answer is missing
    ],
)
def test_client_turns_every_failure_into_jev_error(response: httpx.Response) -> None:
    with pytest.raises(JevError):
        client_with(lambda _: response).ask("s", {"q": {"type": "noul", "instructions": "x"}})


def test_client_turns_timeouts_into_jev_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    with pytest.raises(JevError):
        client_with(handler).ask("s", {"q": {"type": "noul", "instructions": "x"}})


def test_choice_answers_outside_the_options_are_rejected() -> None:
    options = {"a": "A", "b": "B"}
    ok = parse_choice({"choice": "a", "probabilities": {"a": 0.9, "b": 0.1}}, options)
    assert ok.probability == 0.9
    bad_answers: list[dict[str, Any]] = [
        {"choice": "c", "probabilities": {"c": 1.0}},
        {"choice": "a"},
        {"probabilities": {}},
    ]
    for bad in bad_answers:
        with pytest.raises(JevError):
            parse_choice(bad, options)


def test_from_env_needs_a_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("TYPESAFE_API_KEY", raising=False)
    assert JevClient.from_env() is None
    monkeypatch.setenv("TYPESAFE_API_KEY", "k")
    assert JevClient.from_env() is not None


# --- value parser -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("order 19 Dec ka tha", date(2026, 12, 19)),
        ("ordered on December 19th", date(2026, 12, 19)),
        ("Dec 19, 2026", date(2026, 12, 19)),
        ("19/12", date(2026, 12, 19)),
        ("19-12-2026", date(2026, 12, 19)),
        ("2026-12-19", date(2026, 12, 19)),
        ("kal order kiya", date(2026, 12, 21)),
        ("today", TODAY),
        ("25 Dec", None),  # three days ahead: ask, rather than assume last year
        ("4.5% off", None),  # not 4 May
        ("2 decide later", None),  # not 2 December
        ("19 Dec and 20 Dec", None),  # two dates: ambiguous
        ("31 Feb", None),
        ("2027-01-01", None),  # in the future
        ("no date here", None),
        # Follow-ups about the dates Max gave are not order dates.
        ("aur agar 2 Jan tak bhi tracked na dikhe to?", None),
        ("अगर दो जनवरी तक भी tracked नहीं दिखा तो?", None),
        ("2 Jan ko kya karu?", None),  # the coming 2 January, not the last one
        ("what if it isn't tracked by 20 Dec?", None),
        ("aaj tak cashback nahi aaya", None),
        ("aaj bhi tracked nahi hai", None),
        ("aaj order kiya", date(2026, 12, 22)),
        ("10 Dec ko order kiya, aaj dekha to tracked nahi hai", date(2026, 12, 10)),
    ],
)
def test_order_date(text: str, expected: date | None) -> None:
    assert order_date(text, TODAY) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("₹4,000", "4000"),
        ("Rs. 4000 ka order", "4000"),
        ("4000 rs", "4000"),
        ("rupees 1999.50", "1999.5"),
        ("4k ka order", "4000"),
        ("3000 rupaye ka order", "3000"),
        ("INR 2,50,000", "250000"),
        ("₹4000 or ₹5000", None),
        ("4.5% off on 19 Dec", None),
        ("Rs 0", None),
        ("4000", None),  # no currency marker: could be anything
    ],
)
def test_amount_rupees(text: str, expected: str | None) -> None:
    assert amount_rupees(text) == expected


# --- router -----------------------------------------------------------------------------------------


class FakeJev:
    def __init__(
        self,
        intent: str = "missing_cashback",
        intent_p: float = 0.95,
        store: str = "myntra",
        store_p: float = 0.95,
        tracked: str = "no",
        tracked_p: float = 0.95,
        item: str = "fashion",
        item_p: float = 0.95,
        error: bool = False,
    ) -> None:
        self.answers = {
            "intent": _choice(intent, intent_p, INTENTS),
            "store": _choice(
                store, store_p, {**dict.fromkeys(STORES, ""), "other_store": "", "no_store": ""}
            ),
            "tracked": _choice(tracked, tracked_p, TRACKED),
            "item": _choice(item, item_p, ITEM_OPTIONS),
        }
        self.error = error
        self.calls: list[tuple[object, dict[str, Any]]] = []

    def ask(self, state: object, questions: dict[str, Any]) -> dict[str, Any]:
        self.calls.append((state, questions))
        if self.error:
            raise JevError("down")
        return self.answers


def _choice(picked: str, p: float, options: dict[str, str]) -> dict[str, Any]:
    rest = [o for o in options if o != picked]
    probabilities = {picked: p, **{o: (1 - p) / len(rest) for o in rest}}
    return {"type": "choice", "choice": picked, "probabilities": probabilities, "confidence": p}


def router(fake: FakeJev) -> JevRouter:
    return JevRouter(cast(JevClient, fake), Registry(SEED_RULES))


def test_routes_a_clear_missing_cashback_question_straight_to_the_engine() -> None:
    r = router(FakeJev()).route("Myntra cashback nahi aaya, order 19 Dec ka tha", [], TODAY)
    assert r.kind == "answer"
    assert r.tool == "check_missing_cashback"
    assert r.args == {"brand": "myntra", "ordered_on": "2026-12-19", "tracked": "no"}


def test_values_can_come_from_earlier_messages_and_the_latest_wins() -> None:
    fake = FakeJev()
    r = router(fake).route("myntra wala", ["order 18 Dec ka tha", "sorry, 19 Dec"], TODAY)
    assert r.args["ordered_on"] == "2026-12-19"
    state = cast(dict[str, Any], fake.calls[0][0])
    assert state == {
        "latest_message": "myntra wala",
        "earlier_messages_from_user": ["order 18 Dec ka tha", "sorry, 19 Dec"],
    }


def test_asks_jev_all_four_questions_in_one_call() -> None:
    fake = FakeJev()
    router(fake).route("x 19 Dec", [], TODAY)
    assert len(fake.calls) == 1
    questions = fake.calls[0][1]
    assert {k: q["type"] for k, q in questions.items()} == {
        "intent": "choice",
        "store": "choice",
        "tracked": "choice",
        "item": "choice",
    }
    assert set(questions["store"]["criteria"]) == {*STORES, "other_store", "no_store"}


def test_payment_and_rules_routes() -> None:
    pay = router(FakeJev(intent="payment_options")).route(
        "myntra pe ₹4,000 ka order, kaise pay karu?", [], TODAY
    )
    assert (pay.kind, pay.tool, pay.args) == (
        "answer",
        "compare_payment_options",
        {"brand": "myntra", "order_amount_rupees": "4000", "item": "fashion"},
    )
    rules = router(FakeJev(intent="store_rules")).route("myntra ke rules?", [], TODAY)
    assert (rules.kind, rules.tool, rules.args) == ("answer", "get_store_rules", {"brand": "myntra"})


def test_tracked_is_used_only_when_clear() -> None:
    def tracked(fake: FakeJev) -> object:
        return router(fake).route("19 Dec", [], TODAY).args["tracked"]

    assert tracked(FakeJev(tracked="yes")) == "yes"
    assert tracked(FakeJev(tracked="not_said")) == "not_said"
    assert tracked(FakeJev(tracked="no", tracked_p=0.7)) == "not_said"  # never assume on a weak signal


@pytest.mark.parametrize(
    ("fake", "message"),
    [
        (FakeJev(intent_p=0.6), "19 Dec"),  # unsure what the user wants
        (FakeJev(store_p=0.5), "19 Dec"),
        (FakeJev(intent="other", intent_p=0.8), "hello"),  # not sure enough to turn the user away
        (FakeJev(error=True), "19 Dec"),  # Jev down
    ],
)
def test_falls_back_to_claude_whenever_unsure(fake: FakeJev, message: str) -> None:
    assert router(fake).route(message, [], TODAY).kind == "fallback"


@pytest.mark.parametrize(
    ("fake", "message", "line"),
    [
        (FakeJev(), "cashback nahi aaya", "ask_date"),
        (FakeJev(store="no_store"), "19 Dec", "ask_store"),
        (FakeJev(store="other_store"), "19 Dec", "other_store"),
        (FakeJev(intent="payment_options"), "kaise pay karu", "ask_amount"),
        (FakeJev(intent="payment_options", item="not_said"), "₹4000 ka order", "ask_item"),
        (FakeJev(intent="payment_options", item_p=0.5), "₹4000 ka order", "ask_item"),
        (FakeJev(intent="greeting"), "hi bhai", "greeting"),
        (FakeJev(intent="thanks"), "ok thanks", "thanks"),
        (FakeJev(intent="other"), "what's the weather", "off_topic"),
    ],
)
def test_fixed_lines(fake: FakeJev, message: str, line: str) -> None:
    r = router(fake).route(message, [], TODAY)
    assert (r.kind, r.line) == ("line", line)


def test_hellos_need_more_certainty_than_questions() -> None:
    r = router(FakeJev(intent="greeting", intent_p=0.8)).route("hi bhai", [], TODAY)
    assert r.kind == "fallback"


def test_a_bare_number_answers_the_amount_question() -> None:
    r = router(FakeJev(intent="payment_options")).route("4000", ["myntra pe kaise pay karu"], TODAY)
    assert r.args["order_amount_rupees"] == "4000"


def test_a_follow_up_keeps_the_order_date_already_given() -> None:
    r = router(FakeJev()).route("agar 2 Jan tak bhi tracked na dikhe to?", ["Myntra, 10 Dec ka order"], TODAY)
    assert r.args["ordered_on"] == "2026-12-10"


def test_the_item_is_not_asked_for_where_one_rate_covers_everything() -> None:
    r = router(FakeJev(intent="payment_options", store="ajio", item="not_said")).route("4000", [], TODAY)
    assert r.kind == "answer" and r.args["item"] == "not_said"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("20000 ka phone lena hai", "20000"),
        ("headphones 2,500 ka, gift card ya link?", "2500"),
        ("Flipkart pe 4000 ke kapde", "4000"),
        ("Rockerz 450 ke liye best payment?", None),
        ("15 ka order", None),
        ("iPhone 15 ka 70000 ka deal", "70000"),
        ("2000 ka ya 3000 ka phone", None),
        ("Rockerz 450 lena hai", None),  # a model number
    ],
)
def test_a_price_without_a_rupee_sign_counts_only_in_a_payment_question(
    text: str, expected: str | None
) -> None:
    assert amount_rupees(text, bare_number=True) == expected
    assert amount_rupees(text) is None


# --- saved orders and cards -------------------------------------------------------------------------


def with_saved_order() -> Snapshot:
    order = SavedOrder(
        "o1", "flipkart", "OD-1", 399_800, date(2026, 12, 20), "fashion", ProofSource.EXTENSION
    )
    return Snapshot((order,))


def test_a_saved_order_answers_the_date_question() -> None:
    r = router(FakeJev(store="flipkart")).route("Flipkart ka cashback?", [], TODAY, with_saved_order())
    assert (r.kind, r.args["ordered_on"]) == ("answer", "saved")


def test_a_saved_order_answers_the_store_question_too() -> None:
    r = router(FakeJev(store="no_store")).route("mera cashback kahan hai?", [], TODAY, with_saved_order())
    assert (r.kind, r.args["brand"]) == ("answer", "flipkart")


def test_a_date_the_user_gives_wins_over_the_saved_order() -> None:
    r = router(FakeJev(store="flipkart")).route("order 5 Dec ka tha", [], TODAY, with_saved_order())
    assert r.args["ordered_on"] == "2026-12-05"


def test_which_card_needs_only_the_store_and_the_value() -> None:
    r = router(FakeJev(intent="which_card", store="flipkart")).route("20000 ka gift card", [], TODAY)
    assert (r.tool, r.args) == ("choose_card", {"brand": "flipkart", "gift_card_rupees": "20000"})


def test_a_referral_question_needs_no_store_and_finds_the_friend() -> None:
    user = Account(real_today=lambda: TODAY).snapshot()
    how = FakeJev(intent="referral_how", store="no_store", store_p=0.4)
    r = router(how).route("refer karne pe kya milega?", [], TODAY, user)
    assert (r.tool, r.args) == ("check_referrals", {"friend": "all", "about": "how_it_works"})
    fake = FakeJev(intent="referral_status", store="no_store", store_p=0.4)
    everyone = router(fake).route("mera referral reward kab aayega?", [], TODAY, user)
    assert everyone.args == {"friend": "all", "about": "status"}
    one = router(fake).route("Rohan's reward kab aayega?", [], TODAY, user)
    assert one.args == {"friend": "Rohan", "about": "status"}


def test_spoken_tamil_for_not_tracked_is_not_taken_for_tracked() -> None:
    misread = FakeJev(tracked="yes")
    for message, expected in (
        ("Myntra order tracked ஆகல, 10 Dec order", "no"),
        ("மிந்த்ரா ஆர்டர் ட்ராக் ஆகல 10 Dec", "no"),
        ("Myntra tracked-னு காட்டுது ஆனா cashback வரல, 10 Dec", "yes"),  # tracked, but not paid yet
    ):
        assert router(misread).route(message, [], TODAY).args["tracked"] == expected
