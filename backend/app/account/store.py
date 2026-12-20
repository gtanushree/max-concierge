"""What the demo knows about its one sample user: visits to stores, saved orders, claims and permissions.

Held in memory and reset on restart; each visitor has their own. In a real product this would be Maximize's
own order and click data; everything that reads it goes through `Account`, so that is the one place to swap.
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from enum import StrEnum
from threading import RLock

from ..engine.dates import INDIA, today_in_india
from ..engine.money import Paise, rupees
from ..engine.referrals import Friend, FriendOrder, Verdict, verdict_on
from .errors import AccountError as AccountError
from .referrals import new_friend, sample_friends
from .terms import RuleDesk


class NotAllowed(AccountError):
    """The user hasn't turned on order protection for this store."""


class ProofSource(StrEnum):
    EXTENSION = "extension"
    ANDROID = "android"
    SCREENSHOT = "screenshot"
    SAMPLE = "sample"  # came with the demo


# If someone opened a store this many days ago and we have no order, ask whether they bought something.
ASK_AFTER_DAYS = 3
MAX_DAYS_AHEAD = 120


@dataclass(frozen=True, slots=True)
class Visit:
    id: str
    brand: str
    opened_at: datetime
    closed: bool = False  # an order was saved, or the user said they didn't buy


@dataclass(frozen=True, slots=True)
class SavedOrder:
    id: str
    brand: str
    number: str
    amount: Paise
    ordered_on: date
    item: str | None  # one of sample_routes.ITEMS, if the proof says
    source: ProofSource
    opened_at: datetime | None = None  # when they left Maximize for the store
    tracked: bool = False
    claimed_on: date | None = None


@dataclass(frozen=True, slots=True)
class CardSignals:
    """The simulated changes on the "which card" question."""

    category_changed_on: date | None = None
    failed_today: int = 0


@dataclass(frozen=True, slots=True)
class Snapshot:
    """What Max may use to answer. Never changes, so one turn always sees one state."""

    orders: tuple[SavedOrder, ...] = ()
    signals: CardSignals = field(default_factory=CardSignals)
    friends: tuple[Friend, ...] = ()

    def order_for(self, brand: str | None, ordered_on: date | None = None) -> SavedOrder | None:
        """The saved order the user most likely means: untracked, then unclaimed, then the newest."""
        matches = [
            o
            for o in self.orders
            if (brand is None or o.brand == brand) and (ordered_on is None or o.ordered_on == ordered_on)
        ]
        return max(matches, key=lambda o: (not o.tracked, o.claimed_on is None, o.ordered_on), default=None)


class Account:
    def __init__(self, real_today: Callable[[], date] = today_in_india) -> None:
        self._real_today = real_today
        self._lock = RLock()
        self.reset()

    def reset(self) -> None:
        with self._lock:
            self._days_ahead = 0
            self.desk = RuleDesk()
            self._allowed: set[str] = set()
            self._visits: dict[str, Visit] = {}
            self._signals = CardSignals()
            bought = self._real_today() - timedelta(18)
            sample = SavedOrder(
                "sample", "boat", "BT-88213", 199_900, bought, None, ProofSource.SAMPLE, tracked=True
            )
            self._orders: dict[str, SavedOrder] = {sample.id: sample}
            self._friends = {f.id: f for f in sample_friends(self._real_today())}

    # --- the demo clock ---------------------------------------------------------------------------------

    def today(self) -> date:
        return self._real_today() + timedelta(self._days_ahead)

    def real_today(self) -> date:
        return self._real_today()

    def is_ahead(self) -> bool:
        return self._days_ahead > 0

    def move_to(self, day: date) -> None:
        ahead = (day - self._real_today()).days
        if not 0 <= ahead <= MAX_DAYS_AHEAD:
            raise AccountError(f"The demo clock only goes forward, up to {MAX_DAYS_AHEAD} days")
        if any(day < max(o.ordered_on, o.claimed_on or o.ordered_on) for o in self._orders.values()):
            raise AccountError("The demo clock can't go back to before a saved order. Start over instead")
        if any(day < max([f.joined_on, *(o.ordered_on for o in f.orders)]) for f in self._friends.values()):
            raise AccountError("The demo clock can't go back to before a friend joined. Start over instead")
        self._days_ahead = ahead

    def can_reach(self, day: date) -> bool:
        return (day - self._real_today()).days <= MAX_DAYS_AHEAD

    # --- permissions ------------------------------------------------------------------------------------

    def is_allowed(self, brand: str) -> bool:
        return brand in self._allowed

    def allowed(self) -> list[str]:
        return sorted(self._allowed)

    def allow(self, brand: str) -> None:
        with self._lock:
            self._allowed.add(brand)

    def withdraw(self, brand: str) -> None:
        """Turning protection off also deletes what it saved. A claim already sent stays, as a record."""
        with self._lock:
            self._allowed.discard(brand)
            for order in list(self._orders.values()):
                saved_for_user = order.source in (ProofSource.EXTENSION, ProofSource.ANDROID)
                if order.brand == brand and saved_for_user and order.claimed_on is None:
                    del self._orders[order.id]

    # --- visits and orders ------------------------------------------------------------------------------

    def open_store(self, brand: str, at: datetime | None = None) -> Visit:
        with self._lock:
            at = at or datetime.combine(self.today(), datetime.now(INDIA).time())
            visit = Visit(id=uuid.uuid4().hex[:10], brand=brand, opened_at=at)
            self._visits[visit.id] = visit
            return visit

    def visit(self, visit_id: str) -> Visit:
        try:
            return self._visits[visit_id]
        except KeyError:
            raise AccountError("That visit didn't start from Maximize") from None

    def close_visit(self, visit_id: str) -> None:
        with self._lock:
            self._visits[visit_id] = replace(self.visit(visit_id), closed=True)

    def visits_without_order(self) -> list[Visit]:
        today = self.today()
        return [
            v
            for v in self._visits.values()
            if not v.closed and (today - v.opened_at.date()).days >= ASK_AFTER_DAYS
        ]

    def save_order(
        self,
        *,
        brand: str,
        number: str,
        amount: Paise,
        ordered_on: date,
        item: str | None,
        source: ProofSource,
        visit_id: str | None = None,
    ) -> SavedOrder:
        """Save an order once. The same order sent again returns the one we have."""
        with self._lock:
            automatic = source in (ProofSource.EXTENSION, ProofSource.ANDROID)
            if automatic and not self.is_allowed(brand):
                raise NotAllowed("Order protection is off for this store")
            if ordered_on > self.today():
                raise AccountError("The order date is in the future")
            visit = self.visit(visit_id) if visit_id else None
            if automatic and visit is None:
                raise AccountError("Only orders that started from Maximize are saved")
            if visit and visit.brand != brand:
                raise AccountError("That visit was to another store")
            for order in self._orders.values():
                if (order.brand, order.number) == (brand, number):
                    return order
            if automatic and visit and visit.closed:
                raise AccountError("This visit's order was already saved or deleted")
            if automatic:  # the store's page shows the real date, but the visit was on the demo's
                ordered_on += timedelta(self._days_ahead)
            order = SavedOrder(
                id=uuid.uuid4().hex[:10],
                brand=brand,
                number=number,
                amount=amount,
                ordered_on=ordered_on,
                item=item,
                source=source,
                opened_at=visit.opened_at if visit else None,
            )
            self._orders[order.id] = order
            if visit:
                self.close_visit(visit.id)
            return order

    def add_sample_order(self) -> SavedOrder:
        """An untracked order placed today, for trying the story without the extension."""
        with self._lock:
            return self.save_order(
                brand="flipkart",
                number="OD-3413-8835",
                amount=399_800,
                ordered_on=self.today(),
                item="fashion",
                source=ProofSource.SAMPLE,
                visit_id=self.open_store("flipkart").id,
            )

    def order(self, order_id: str) -> SavedOrder:
        try:
            return self._orders[order_id]
        except KeyError:
            raise AccountError("No such order") from None

    def delete_order(self, order_id: str) -> None:
        with self._lock:
            self.order(order_id)
            del self._orders[order_id]

    def mark_claimed(self, order_id: str) -> SavedOrder:
        """Record that the user sent the claim. Sending it twice changes nothing: stores take one claim."""
        with self._lock:
            order = self.order(order_id)
            if order.claimed_on is None:
                order = replace(order, claimed_on=self.today())
                self._orders[order_id] = order
            return order

    # --- referrals --------------------------------------------------------------------------------------

    def friends(self) -> list[Friend]:
        with self._lock:
            return sorted(self._friends.values(), key=lambda f: f.joined_on, reverse=True)

    def _friend(self, friend_id: str) -> Friend:
        try:
            return self._friends[friend_id]
        except KeyError:
            raise AccountError("No such friend") from None

    def friend_joins(self) -> None:
        with self._lock:
            friend = new_friend(self.today())
            self._friends.setdefault(friend.id, friend)

    def friend_orders(self, friend_id: str) -> None:
        with self._lock:
            friend = self._friend(friend_id)
            if len(friend.orders) >= 5:
                raise AccountError("That's enough sample orders for one friend")
            order = FriendOrder(rupees(4_000), self.today())
            self._friends[friend_id] = replace(friend, orders=(*friend.orders, order))

    def decide_friend(self, friend_id: str, *, real: bool) -> None:
        with self._lock:
            friend = self._friend(friend_id)
            if verdict_on(friend, self.today()) is not Verdict.REVIEW:
                raise AccountError("This referral isn't waiting for an answer")
            self._friends[friend_id] = replace(friend, cleared=real)

    # --- card signals, and what Max sees ----------------------------------------------------------------

    def set_signals(self, *, category_changed: bool, failed_today: int) -> None:
        with self._lock:
            since = self._signals.category_changed_on or self.today()
            self._signals = CardSignals(since if category_changed else None, failed_today)

    def snapshot(self) -> Snapshot:
        with self._lock:
            return Snapshot(tuple(self._orders.values()), self._signals, tuple(self.friends()))
