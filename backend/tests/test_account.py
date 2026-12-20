"""The sample account: what is saved, when it's allowed, and what Max does with it."""

import json
from collections.abc import Iterator
from datetime import date, datetime
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.account.api import get_account, get_claude
from app.account.store import (
    Account,
    AccountError,
    CardSignals,
    NotAllowed,
    ProofSource,
    SavedOrder,
    Snapshot,
)
from app.concierge.tools import run_tool
from app.engine.rules import Registry
from app.engine.seed import SEED_RULES
from app.main import app

TODAY = date(2026, 12, 20)
REGISTRY = Registry(SEED_RULES)
ORDER = {"brand": "flipkart", "number": "OD-1", "amount_paise": 399_800, "ordered_on": "2026-12-20"}


@pytest.fixture
def account() -> Account:
    return Account(real_today=lambda: TODAY)


@pytest.fixture
def client(account: Account) -> Iterator[TestClient]:
    app.dependency_overrides[get_account] = lambda: account
    yield TestClient(app)
    app.dependency_overrides.clear()


def visit(client: TestClient, brand: str = "flipkart") -> str:
    return str(client.post("/account/visits", json={"brand": brand}).json()["id"])


def save(client: TestClient, **changes: Any) -> Any:
    return client.post("/account/orders", json={**ORDER, "source": "extension", "item": "fashion"} | changes)


def flipkart(view: dict[str, Any]) -> list[dict[str, Any]]:
    return [o for o in view["orders"] if o["brand"] == "flipkart"]


# --- when an order may be saved ---------------------------------------------------------------------------


def test_nothing_is_saved_without_permission(client: TestClient) -> None:
    assert save(client, visit_id=visit(client)).status_code == 403
    assert flipkart(client.get("/account").json()) == []


def test_nothing_is_saved_without_a_visit_from_maximize(client: TestClient) -> None:
    client.put("/account/protection/flipkart", json={"on": True})
    assert save(client).status_code == 422
    assert save(client, visit_id="made-up").status_code == 422
    assert save(client, visit_id=visit(client, "ajio")).status_code == 422


def test_permission_is_per_store(client: TestClient) -> None:
    client.put("/account/protection/ajio", json={"on": True})
    assert save(client, visit_id=visit(client)).status_code == 403


def test_the_same_order_is_saved_once(client: TestClient) -> None:
    client.put("/account/protection/flipkart", json={"on": True})
    visit_id = visit(client)
    first, second = save(client, visit_id=visit_id), save(client, visit_id=visit_id)
    assert first.status_code == second.status_code == 200
    assert first.json()["id"] == second.json()["id"]


def test_withdrawing_permission_deletes_what_it_saved(client: TestClient) -> None:
    client.put("/account/protection/flipkart", json={"on": True})
    save(client, visit_id=visit(client))
    save(client, number="OD-2", source="screenshot")  # the user sent this one themselves
    view = client.put("/account/protection/flipkart", json={"on": False}).json()
    assert [o["number"] for o in flipkart(view)] == ["OD-2"]


def test_a_future_order_date_is_refused(account: Account) -> None:
    with pytest.raises(AccountError):
        account.save_order(
            brand="flipkart",
            number="X",
            amount=100,
            ordered_on=date(2026, 12, 21),
            item=None,
            source=ProofSource.SCREENSHOT,
        )


def test_automatic_proof_needs_permission_in_the_store_itself(account: Account) -> None:
    v = account.open_store("flipkart", datetime(2026, 12, 20, 10))
    with pytest.raises(NotAllowed):
        account.save_order(
            brand="flipkart",
            number="X",
            amount=100,
            ordered_on=TODAY,
            item=None,
            source=ProofSource.ANDROID,
            visit_id=v.id,
        )


# --- from order to claim ----------------------------------------------------------------------------------


def test_the_story_from_order_to_claim(client: TestClient) -> None:
    client.put("/account/protection/flipkart", json={"on": True})
    order = save(client, visit_id=visit(client)).json()
    assert (order["status"], order["amount"], order["cashback"]) == ("waiting", "₹3,998", "₹267")
    assert (order["file_from"], order["last_day"], order["tracking_until"]) == ("2 Jan", "9 Jan", "19 Jan")

    claim = f"/account/orders/{order['id']}/claim"
    assert client.post(claim).status_code == 422  # too early

    view = client.get("/account").json()
    assert view["jump_to"] == "2027-01-02"
    view = client.put("/account/clock", json={"to": view["jump_to"]}).json()
    assert (view["today"], flipkart(view)[0]["status"]) == ("2 Jan", "file_now")

    sent = flipkart(client.post(claim).json())[0]
    assert (sent["status"], sent["claimed_on"]) == ("claimed", "2 Jan")
    assert "OD-1" in sent["message"] and "₹3,998" in sent["message"] and "through Maximize" in sent["message"]
    client.put("/account/clock", json={"to": "2027-01-05"})
    assert flipkart(client.post(claim).json())[0]["claimed_on"] == "2 Jan"  # one claim only

    view = client.post("/account/reset").json()
    assert (view["today"], flipkart(view), view["protected"]) == ("20 Dec", [], [])


def test_the_message_only_claims_a_visit_we_saw(client: TestClient) -> None:
    assert "through Maximize" not in save(client, source="screenshot").json()["message"]


def test_a_store_that_takes_no_claims_has_nothing_to_send(client: TestClient) -> None:
    order = save(client, brand="myntra", source="screenshot").json()
    assert (order["status"], order["message"], order["last_day"]) == ("no_claims", None, None)
    assert client.post(f"/account/orders/{order['id']}/claim").status_code == 422


def test_a_visit_with_no_order_is_asked_about_after_three_days(client: TestClient) -> None:
    visit_id = visit(client)
    assert client.get("/account").json()["visits_without_order"] == []
    view = client.put("/account/clock", json={"to": "2026-12-23"}).json()
    assert [v["id"] for v in view["visits_without_order"]] == [visit_id]
    assert client.post(f"/account/visits/{visit_id}/no-order").json()["visits_without_order"] == []


# --- what Max says about it -------------------------------------------------------------------------------


def saved(**changes: Any) -> SavedOrder:
    base: dict[str, Any] = {
        "id": "o1",
        "brand": "flipkart",
        "number": "OD-1",
        "amount": 399_800,
        "ordered_on": TODAY,
        "item": "fashion",
        "source": ProofSource.EXTENSION,
    }
    return SavedOrder(**base | changes)


def check(user: Snapshot, today: date, **changes: Any) -> Any:
    args = {"brand": "flipkart", "ordered_on": "saved", "tracked": "not_said"} | changes
    return run_tool(REGISTRY, today, "check_missing_cashback", args, user)


def test_max_uses_the_saved_order_without_asking_for_a_date() -> None:
    result = check(Snapshot((saved(),)), date(2027, 1, 2))
    assert result.facts["status"] == "file_now"
    assert result.facts["order"] == {"id": "o1", "number": "OD-1", "amount": "₹3,998"}
    assert "assumption" not in result.facts  # we know it isn't tracked
    say = json.loads(result.text)["say"]
    assert "just tell me" in say and "9 Jan" in say and "₹3,998" in say


def test_without_a_saved_order_max_must_ask() -> None:
    result = check(Snapshot(), TODAY)
    assert result.is_error and "Ask the user" in result.text


def test_a_sent_claim_is_not_suggested_again() -> None:
    result = check(Snapshot((saved(claimed_on=date(2027, 1, 2)),)), date(2027, 1, 4))
    assert result.facts["status"] == "claimed"
    assert "2 Jan" in result.facts["advice"]
    assert "claim_kit" not in result.facts


def test_another_order_date_is_not_mixed_up_with_the_saved_one() -> None:
    result = check(Snapshot((saved(),)), date(2027, 1, 2), ordered_on="2026-12-25")
    assert "order" not in result.facts


def test_untracked_orders_come_before_tracked_ones() -> None:
    newer = saved(id="o2", ordered_on=date(2026, 12, 25), tracked=True)
    order = Snapshot((newer, saved())).order_for("flipkart")
    assert order is not None and order.id == "o1"


# --- which card -------------------------------------------------------------------------------------------


def best_card(signals: CardSignals) -> tuple[str, bool]:
    args = {"brand": "flipkart", "gift_card_rupees": "20000"}
    facts = run_tool(REGISTRY, TODAY, "choose_card", args, Snapshot(signals=signals)).facts
    assert facts is not None
    best = facts["best_first"][0]
    return best["label"][:6], best["suggest_small_test_first"]


def test_the_card_advice_changes_by_itself() -> None:
    assert best_card(CardSignals()) == ("Card A", False)
    assert best_card(CardSignals(failed_today=8)) == ("Card A", False)
    assert best_card(CardSignals(failed_today=16)) == ("Card B", False)


def test_a_visible_change_lowers_trust_before_anyone_loses_money() -> None:
    assert best_card(CardSignals(category_changed_on=TODAY)) == ("Card A", True)
    assert best_card(CardSignals(category_changed_on=TODAY, failed_today=5))[0] == "Card B"


def test_the_signals_reach_the_page(client: TestClient) -> None:
    client.put("/account/signals", json={"category_changed": True, "failed_today": 5})
    facts = client.get("/account/cards", params={"brand": "flipkart", "amount": "20000"}).json()
    assert facts["best_first"][0]["label"].startswith("Card B")
    assert any("changed category" in w["text"] for w in facts["why"])


# --- screenshots ------------------------------------------------------------------------------------------


def claude_reading(client: TestClient, **fields: Any) -> None:
    reading = {
        "is_order_confirmation": True,
        "store": "flipkart",
        "order_number": "OD-9",
        "amount_rupees": "1,999.50",
        "ordered_on": "2026-12-18",
        "item": "fashion",
    } | fields
    reply = SimpleNamespace(
        stop_reason="end_turn", content=[SimpleNamespace(type="text", text=json.dumps(reading))]
    )
    fake = SimpleNamespace(messages=SimpleNamespace(create=lambda **_: reply))
    app.dependency_overrides[get_claude] = lambda: fake


def send_picture(client: TestClient, kind: str = "image/png", body: bytes = b"png") -> Any:
    return client.post("/account/screenshot", content=body, headers={"content-type": kind})


def test_a_screenshot_is_read_but_not_saved(client: TestClient) -> None:
    claude_reading(client)
    body = send_picture(client).json()
    assert (body["brand"], body["number"], body["amount_paise"]) == ("flipkart", "OD-9", 199_950)
    assert flipkart(client.get("/account").json()) == []


def test_what_cannot_be_read_is_left_for_the_user(client: TestClient) -> None:
    claude_reading(client, amount_rupees="about 2000", ordered_on="2027-05-01", store=None)
    body = send_picture(client).json()
    assert (body["brand"], body["amount_paise"], body["ordered_on"]) == (None, None, None)


def test_other_pictures_are_refused(client: TestClient) -> None:
    claude_reading(client, is_order_confirmation=False)
    assert send_picture(client).status_code == 422
    assert send_picture(client, "image/gif").status_code == 415
    assert send_picture(client, body=b"x" * (5 * 1024 * 1024 + 1)).status_code == 413


# --- found in review -----------------------------------------------------------------------------------


def test_an_order_placed_after_the_clock_moved_is_dated_on_the_demo_day(client: TestClient) -> None:
    client.put("/account/protection/flipkart", json={"on": True})
    today = client.put("/account/clock", json={"to": "2027-01-05"}).json()["today"]
    order = save(client, visit_id=visit(client), ordered_on="2026-12-20").json()
    assert (order["ordered_on"], order["status"]) == (today, "waiting")


def test_deleted_proof_does_not_come_back_when_the_page_reloads(client: TestClient) -> None:
    client.put("/account/protection/flipkart", json={"on": True})
    visit_id = visit(client)
    order = save(client, visit_id=visit_id).json()
    client.delete(f"/account/orders/{order['id']}")
    assert save(client, visit_id=visit_id).status_code == 422


def test_the_clock_cannot_go_back_to_before_an_order(client: TestClient) -> None:
    client.put("/account/clock", json={"to": "2027-01-05"})
    client.post("/account/sample-order")
    assert client.put("/account/clock", json={"to": None}).status_code == 422
    assert client.get("/account").status_code == 200


def test_absurd_amounts_are_refused(client: TestClient) -> None:
    pay = client.get("/account/pay", params={"brand": "flipkart", "amount": "1e30", "item": "fashion"})
    assert pay.status_code == 422
