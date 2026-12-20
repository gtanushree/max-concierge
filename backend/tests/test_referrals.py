"""Referrals: never pay out more than was earned, always give a date, and never accuse a family."""

import json
from collections.abc import Iterator
from datetime import date, timedelta
from itertools import product
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.account.api import get_account
from app.account.store import Account
from app.concierge.tools import run_tool
from app.engine.money import rupees
from app.engine.referrals import (
    EACH_UP_TO,
    Friend,
    FriendOrder,
    Signals,
    Stage,
    Verdict,
    check,
    split,
    standing,
)
from app.engine.rules import Registry
from app.engine.seed import SEED_RULES
from app.main import app

TODAY = date(2026, 12, 20)


@pytest.fixture
def account() -> Account:
    return Account(real_today=lambda: TODAY)


@pytest.fixture
def client(account: Account) -> Iterator[TestClient]:
    app.dependency_overrides[get_account] = lambda: account
    yield TestClient(app)
    app.dependency_overrides.clear()


def ago(days: int) -> date:
    return TODAY - timedelta(days)


@pytest.mark.parametrize("amount", [0, 1, 9_999, 399_800, 400_000, 100_000_000])
@pytest.mark.parametrize("percent", ["1", "3", "6"])
def test_rewards_never_exceed_half_of_what_was_kept(amount: int, percent: str) -> None:
    s = split(amount, kept_percent=percent)
    assert 2 * s.each <= s.kept / 2
    assert s.each <= EACH_UP_TO
    assert s.left >= 0


def test_a_friend_is_paid_for_up_to_the_limit_and_no_further() -> None:
    orders = tuple(FriendOrder(rupees(8_000), ago(100 + i)) for i in range(4))
    s = standing(Friend("a", "A", ago(200), orders), TODAY)
    assert (s.stage, s.earned, s.waiting) == (Stage.COMPLETE, EACH_UP_TO, 0)


def test_nothing_is_earned_until_the_day_the_store_confirms() -> None:
    friend = Friend("a", "A", ago(95), (FriendOrder(rupees(4_000), ago(89)),))
    before, after = standing(friend, TODAY), standing(friend, TODAY + timedelta(1))
    assert (before.stage, before.earned, before.waiting) == (Stage.ORDERED, 0, rupees(30))
    assert before.next_on == TODAY + timedelta(1)
    assert (after.stage, after.earned, after.next_on) == (Stage.EARNING, rupees(30), None)


@pytest.mark.parametrize(
    ("signals", "verdict"),
    [
        (Signals(), Verdict.PAY),
        (Signals(same_network=True), Verdict.PAY),
        (Signals(same_device=True), Verdict.REVIEW),
        (Signals(same_payment=True), Verdict.REVIEW),
        (Signals(same_device=True, same_payment=True), Verdict.REFUSE),
        (Signals(had_account=True), Verdict.REFUSE),
        (Signals(accounts_on_device=2), Verdict.PAY),
        (Signals(accounts_on_device=3), Verdict.REVIEW),
        (Signals(accounts_on_device=6), Verdict.REFUSE),
    ],
)
def test_checks(signals: Signals, verdict: Verdict) -> None:
    found, reasons = check(signals)
    assert found is verdict
    assert reasons


def test_one_more_bad_sign_never_makes_the_verdict_kinder() -> None:
    order = [Verdict.PAY, Verdict.REVIEW, Verdict.REFUSE]
    yes_no = (False, True)
    for had, payment, network, accounts in product(yes_no, yes_no, yes_no, (1, 3, 6)):

        def found(same_device: bool) -> int:
            signals = Signals(had, same_device, payment, network, accounts)  # noqa: B023 (used at once)
            return order.index(check(signals)[0])

        assert found(True) >= found(False)


def test_a_check_nobody_answers_in_time_goes_the_friends_way() -> None:
    friend = Friend("a", "A", ago(3), signals=Signals(same_device=True))
    assert standing(friend, TODAY).stage is Stage.CHECKING
    assert standing(friend, TODAY + timedelta(1)).stage is Stage.JOINED


def test_rewards_are_held_while_we_check_and_gone_if_refused() -> None:
    friend = Friend("a", "A", TODAY, (FriendOrder(rupees(4_000), ago(90)),), Signals(same_device=True))
    s = standing(friend, TODAY)
    assert (s.stage, s.earned, s.waiting) == (Stage.CHECKING, 0, rupees(30))
    fake = Friend("a", "A", TODAY, friend.orders, Signals(had_account=True))
    assert standing(fake, TODAY).earned == standing(fake, TODAY).waiting == 0


def referrals(client: TestClient) -> dict[str, Any]:
    view: dict[str, Any] = client.get("/account").json()["referrals"]
    return view


def row(view: dict[str, Any], name: str) -> dict[str, Any]:
    found: dict[str, Any] = next(f for f in view["friends"] if f["name"] == name)
    return found


def test_the_whole_story(client: TestClient) -> None:
    assert (referrals(client)["earned"], referrals(client)["on_the_way"]) == ("₹145", "₹30")
    client.post("/account/referrals/friends")
    client.post("/account/referrals/friends")  # joining twice is still one friend
    assert len(referrals(client)["friends"]) == 5
    client.post("/account/referrals/friends/aisha/order")
    aisha = row(referrals(client), "Aisha")
    assert (aisha["stage"], aisha["next_day"], aisha["can_jump"]) == ("ordered", "20 Mar", True)
    client.put("/account/clock", json={"to": aisha["next_on"]})
    assert row(referrals(client), "Aisha")["earned"] == "₹30"
    assert referrals(client)["earned"] == "₹205"
    assert client.put("/account/clock", json={"to": None}).status_code == 200  # the order was on the real day


def test_the_clock_cannot_go_back_before_a_friends_order(client: TestClient) -> None:
    client.put("/account/clock", json={"to": "2027-01-05"})
    client.post("/account/referrals/friends")
    assert client.put("/account/clock", json={"to": None}).status_code == 422


def test_a_review_is_answered_once(client: TestClient) -> None:
    assert [r["name"] for r in referrals(client)["to_review"]] == ["Dev"]
    url = "/account/referrals/friends/dev/review"
    assert client.post(url, json={"real": False}).json()["referrals"]["to_review"] == []
    assert row(referrals(client), "Dev")["stage"] == "refused"
    assert client.post(url, json={"real": True}).status_code == 422


def test_people_being_checked_are_not_told_why(client: TestClient) -> None:
    assert "phone" not in str(referrals(client)["friends"]).lower()
    snapshot = Account(real_today=lambda: TODAY).snapshot()
    result = run_tool(Registry(SEED_RULES), TODAY, "check_referrals", {"friend": "Dev"}, snapshot)
    assert "phone" not in result.text.lower()
    assert "22 Dec" in result.text


def test_what_max_says() -> None:
    snapshot = Account(real_today=lambda: TODAY).snapshot()

    def say(friend: str) -> str:
        return run_tool(Registry(SEED_RULES), TODAY, "check_referrals", {"friend": friend}, snapshot).text

    assert "You've earned ₹145" in say("all") and "Meera by 19 Jan" in say("all")
    assert "No order yet" in say("Rohan")
    assert "No friend called Zoya" in say("Zoya")


def test_a_returned_order_shares_nothing(client: TestClient) -> None:
    paid = client.post("/account/referrals/check", json={}).json()
    assert (paid["kept"], paid["each"], paid["left"]) == ("₹120", "₹30", "₹60")
    back = client.post("/account/referrals/check", json={"returned": True}).json()
    assert (back["kept"], back["each"], back["left"]) == ("₹0", "₹0", "₹0")


def test_max_explains_it_without_the_share_he_once_retold_wrongly() -> None:
    args = {"friend": "all", "about": "how_it_works"}
    said = json.loads(run_tool(Registry(SEED_RULES), TODAY, "check_referrals", args).text)["say"]
    assert "₹100" in said and "half" not in said.lower()
