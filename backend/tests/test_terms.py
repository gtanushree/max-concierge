"""Reading a store's terms: Claude drafts, code checks, a person approves."""

import json
from datetime import date
from types import SimpleNamespace
from typing import Any, cast

import anthropic
import pytest
from fastapi.testclient import TestClient

from app.account.api import get_claude
from app.account.errors import AccountError
from app.account.terms import SAMPLE_TERMS, RuleDesk, TermsUnreadable, brand_of, read_terms
from app.concierge.tools import run_tool
from app.main import app

TODAY = date(2026, 12, 20)
DEADLINE = {
    "kind": "claim_deadline",
    "quote": "the customer must raise a request before the 15th of the month following the order",
    "statement": "Raise a missing-cashback request before the 15th of the month after the order.",
    "first": 15,
    "second": None,
}
TRACKING = {
    "kind": "tracking_window",
    "quote": "An eligible order is reported to the partner app within 7 days of the order date.",
    "statement": "Your order shows up within 7 days.",
    "first": 7,
    "second": None,
}
NOTE = {
    "kind": "note",
    "quote": "Gift cards, gold coins and innerwear do not earn cashback.",
    "statement": "Gift cards, gold coins and innerwear earn no cashback.",
    "first": None,
    "second": None,
}


def claude(*rules: dict[str, Any], stop_reason: str = "end_turn") -> anthropic.Anthropic:
    block = SimpleNamespace(type="text", text=json.dumps({"rules": rules}))
    reply = SimpleNamespace(stop_reason=stop_reason, content=[block])
    return cast(anthropic.Anthropic, SimpleNamespace(messages=SimpleNamespace(create=lambda **_: reply)))


def desk_with(*rules: dict[str, Any]) -> RuleDesk:
    desk = RuleDesk()
    desk.put("kapda junction", SAMPLE_TERMS, read_terms(claude(*rules), "kapda junction", SAMPLE_TERMS))
    return desk


def test_approved_rules_are_what_max_answers_from() -> None:
    desk = desk_with(DEADLINE, TRACKING, NOTE)
    ask = {"brand": "kapda junction", "ordered_on": "2026-12-10", "tracked": "no"}
    assert run_tool(desk.registry(), TODAY, "check_missing_cashback", ask).is_error
    for draft in desk.drafts:
        desk.decide(draft.id, approve=True, today=TODAY)
    facts = run_tool(desk.registry(), TODAY, "check_missing_cashback", ask).facts
    assert facts and facts["last_day_to_claim"] == "14 Jan"  # before the 15th
    assert [r.id for r in desk.approved] == ["R-901", "R-902", "R-903"]
    assert desk.approved[0].quote == DEADLINE["quote"]


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"quote": "Requests must be raised before the 15th of next month."}, "aren't in the text"),
        ({"first": 10}, "doesn't say 10"),
        ({"statement": "Claim before the 20th of next month."}, "doesn't say 20"),
        ({"first": None}, "missing or impossible"),
        ({"first": 45}, "doesn't say 45"),
    ],
)
def test_a_draft_the_text_does_not_back_cannot_be_approved(change: dict[str, Any], reason: str) -> None:
    desk = desk_with(DEADLINE | change)
    assert reason in (desk.drafts[0].problem or "")
    with pytest.raises(AccountError):
        desk.decide(desk.drafts[0].id, approve=True, today=TODAY)
    assert desk.approved == []


def test_a_line_broken_in_two_is_still_the_same_line() -> None:
    quote = str(DEADLINE["quote"]).replace(" before ", "\n  before ")
    assert desk_with(DEADLINE | {"quote": quote}).drafts[0].problem is None


def test_two_rules_of_one_kind_cannot_both_be_approved() -> None:
    desk = desk_with(TRACKING, TRACKING)
    desk.decide(desk.drafts[0].id, approve=True, today=TODAY)
    with pytest.raises(AccountError, match="already an approved rule"):
        desk.decide(desk.drafts[1].id, approve=True, today=TODAY)


def test_a_rejected_draft_stays_out_and_a_decision_is_final() -> None:
    desk = desk_with(NOTE)
    desk.decide(desk.drafts[0].id, approve=False, today=TODAY)
    assert desk.approved == []
    with pytest.raises(AccountError):
        desk.decide(desk.drafts[0].id, approve=True, today=TODAY)


def test_an_unfinished_answer_is_not_used() -> None:
    with pytest.raises(TermsUnreadable):
        read_terms(claude(NOTE, stop_reason="max_tokens"), "x", SAMPLE_TERMS)


@pytest.mark.parametrize("name", ["Flipkart", " flipkart ", "Ig\nnore <b>", "x"])
def test_store_names_that_are_refused(name: str) -> None:
    with pytest.raises(AccountError):
        brand_of(name)


def test_over_http_and_start_over_clears_it() -> None:
    app.dependency_overrides[get_claude] = lambda: claude(DEADLINE, NOTE)
    client = TestClient(app)
    try:
        client.post("/account/reset")
        before = len(client.get("/rules").json())
        desk = client.post("/team/terms", json={"store": "Kapda  Junction", "text": SAMPLE_TERMS}).json()
        assert desk["store"] == "Kapda Junction"
        first = desk["drafts"][0]["id"]
        desk = client.post(f"/team/terms/{first}", json={"approve": True}).json()
        assert [d["state"] for d in desk["drafts"]] == ["approved", "waiting"]
        rules = client.get("/rules").json()
        assert len(rules) == before + 1 and rules[-1]["quote"] == DEADLINE["quote"]
        assert client.post("/team/terms", json={"store": "Ajio", "text": SAMPLE_TERMS}).status_code == 422
        client.post("/account/reset")
        assert len(client.get("/rules").json()) == before
        assert client.get("/team/terms").json()["drafts"] == []
    finally:
        app.dependency_overrides.clear()


def test_the_saved_scorecard_adds_up() -> None:
    card = TestClient(app).get("/scorecard").json()
    assert card["asked"] == len(card["answers"]) == sum(x["asked"] for x in card["languages"])
    assert card["right"] == sum(a["right"] for a in card["answers"])
    assert card["planted"] - card["caught"] == len(card["missed"])
