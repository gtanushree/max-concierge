"""What the site, the extension and the phone demo draw, worked out from one account."""

from datetime import date, datetime
from typing import Any

from pydantic import BaseModel

from ..concierge.sample_routes import expected_cashback
from ..engine.claims import ClaimAssessment, ClaimStatus, assess_claim
from ..engine.money import format_inr
from ..engine.rules import Registry
from ..engine.seed import SEED_RULES, store_name
from .referrals import ANSWER_PROMISE, referral_facts, to_review
from .store import Account, ProofSource, SavedOrder, Visit

REGISTRY = Registry(SEED_RULES)

SOURCES = {
    ProofSource.EXTENSION: "Saved by the browser extension",
    ProofSource.ANDROID: "Saved by the Android app",
    ProofSource.SCREENSHOT: "Read from your screenshot",
    ProofSource.SAMPLE: "Sample order",
}


class OrderView(BaseModel):
    id: str
    brand: str
    store: str
    number: str
    amount: str
    cashback: str | None
    ordered_on: str
    opened_at: str | None
    proof: str
    status: str  # a ClaimStatus, or "claimed"
    tracking_until: str
    file_from: str | None
    last_day: str | None
    claimed_on: str | None
    deadline_before_tracking_ends: bool
    rule_ids: tuple[str, ...]
    message: str | None  # the claim, ready to send; None if there's nothing to claim


class VisitView(BaseModel):
    id: str
    brand: str
    store: str
    opened_on: str


class AccountView(BaseModel):
    today: str
    ahead: bool  # the demo clock has been moved
    jump_to: date | None  # the next day something happens
    jump_to_label: str | None
    protected: list[str]
    orders: list[OrderView]
    visits_without_order: list[VisitView]
    waiting_to_confirm: str
    category_changed: bool
    failed_today: int
    referrals: dict[str, Any]


def _day(d: date) -> str:
    return f"{d.day} {d:%b}"


def _time(t: datetime) -> str:
    return f"{_day(t.date())}, {t:%I:%M %p}".replace(" 0", " ").lower().replace(f"{t:%b}".lower(), f"{t:%b}")


def assess(order: SavedOrder, today: date) -> ClaimAssessment:
    return assess_claim(
        REGISTRY, brand=order.brand, ordered_on=order.ordered_on, today=today, tracked=order.tracked
    )


def _claim_message(order: SavedOrder) -> str:
    """Only what we know to be true. A visit through Maximize is claimed only when we saw one."""
    store = store_name(order.brand)
    lines = [
        f"The cashback for my {store} order isn't showing as tracked.",
        "",
        f"Order ID: {order.number}",
        f"Order date: {order.ordered_on.day} {order.ordered_on:%b %Y}",
        f"Order amount: {format_inr(order.amount)}",
    ]
    if order.opened_at:
        lines.append(f"Opened {store} through Maximize: {_time(order.opened_at)}")
    return "\n".join([*lines, "", "Please check this and tell me the result."])


def order_view(order: SavedOrder, today: date) -> OrderView:
    a = assess(order, today)
    cashback = expected_cashback(order.brand, order.item, order.amount)
    claimable = a.status in (ClaimStatus.WAITING, ClaimStatus.FILE_NOW)
    return OrderView(
        id=order.id,
        brand=order.brand,
        store=store_name(order.brand),
        number=order.number,
        amount=format_inr(order.amount),
        cashback=format_inr(cashback // 100 * 100) if cashback else None,
        ordered_on=_day(order.ordered_on),
        opened_at=_time(order.opened_at) if order.opened_at else None,
        proof=SOURCES[order.source],
        status="claimed" if order.claimed_on else a.status.value,
        tracking_until=_day(a.tracking_window_ends_on),
        file_from=_day(a.file_from) if a.file_from else None,
        last_day=_day(a.last_day_to_claim) if a.last_day_to_claim else None,
        claimed_on=_day(order.claimed_on) if order.claimed_on else None,
        deadline_before_tracking_ends=a.deadline_before_tracking_ends,
        rule_ids=a.rule_ids,
        message=_claim_message(order) if claimable or order.claimed_on else None,
    )


def _referrals(account: Account, today: date) -> dict[str, Any]:
    friends = account.friends()
    facts = referral_facts(friends, today)
    for row in facts["friends"]:
        due = row["next_on"]
        row["can_jump"] = due is not None and account.can_reach(date.fromisoformat(due))
    return facts | {"to_review": to_review(friends, today), "answer_promise": ANSWER_PROMISE}


def account_view(account: Account) -> AccountView:
    today = account.today()
    snapshot = account.snapshot()
    orders = sorted(snapshot.orders, key=lambda o: (o.ordered_on, o.id), reverse=True)
    upcoming = [
        a.file_from
        for o in orders
        if o.claimed_on is None
        for a in [assess(o, today)]
        if a.status is ClaimStatus.WAITING and a.file_from is not None
    ]
    jump_to = min(upcoming, default=None)
    waiting = sum((expected_cashback(o.brand, o.item, o.amount) or 0) // 100 * 100 for o in orders)
    return AccountView(
        today=_day(today),
        ahead=account.is_ahead(),
        jump_to=jump_to,
        jump_to_label=_day(jump_to) if jump_to else None,
        protected=account.allowed(),
        orders=[order_view(o, today) for o in orders],
        visits_without_order=[_visit_view(v) for v in account.visits_without_order()],
        waiting_to_confirm=format_inr(waiting),
        category_changed=snapshot.signals.category_changed_on is not None,
        failed_today=snapshot.signals.failed_today,
        referrals=_referrals(account, today),
    )


def _visit_view(visit: Visit) -> VisitView:
    return VisitView(
        id=visit.id, brand=visit.brand, store=store_name(visit.brand), opened_on=_day(visit.opened_at.date())
    )


class VisitInfo(BaseModel):
    id: str
    brand: str
    store: str
    opened_at: str
    protected: bool


def visit_info(account: Account, visit: Visit) -> VisitInfo:
    return VisitInfo(
        id=visit.id,
        brand=visit.brand,
        store=store_name(visit.brand),
        opened_at=_time(visit.opened_at),
        protected=account.is_allowed(visit.brand),
    )
