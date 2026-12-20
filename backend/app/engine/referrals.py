"""Referral rewards: who is paid, how much, when, and which referrals a person should look at first.

Half of what Maximize keeps on a friend's confirmed orders is shared equally by the two people, up to a cap.
So a referral can never cost more than it has already earned, and nothing has to be taken back later.

The amounts and limits are our proposal. The bans come from Maximize's own terms, named beside each reason.
"""

from dataclasses import dataclass
from datetime import date, timedelta
from enum import StrEnum

from .money import Paise, percent_of, rupees

EACH_UP_TO: Paise = rupees(100)
SHARED_PERCENT = 50  # of what Maximize keeps on an order
KEPT_PERCENT = "3"  # what Maximize keeps after cashback. Made up: we don't know the real figure
CONFIRMED_AFTER_DAYS = 90  # the longest validation the stores' pages give (45-90 days), so never late
ANSWER_WITHIN_DAYS = 3

SHARED_DEVICE_REVIEW = 3  # accounts on one phone before a person looks
SHARED_DEVICE_REFUSE = 6

NEW_STEPS = "Terms 17.2"  # rewarded only after genuine steps and validation
NO_FAKES = "Terms 17.3"  # no self-referrals, duplicate identities or coordinated devices
OURS = "Our proposal"


class Verdict(StrEnum):
    PAY = "pay"
    REVIEW = "review"
    REFUSE = "refuse"


@dataclass(frozen=True, slots=True)
class Signals:
    """What is known about a new account next to the person who invited it."""

    had_account: bool = False
    same_device: bool = False
    same_payment: bool = False  # the same UPI ID or card
    same_network: bool = False
    accounts_on_device: int = 1


@dataclass(frozen=True, slots=True)
class Reason:
    text: str
    basis: str


def check(s: Signals) -> tuple[Verdict, tuple[Reason, ...]]:
    """One odd sign gets a second look, never an accusation: families share phones, cards and Wi-Fi."""
    refuse: list[Reason] = []
    review: list[Reason] = []
    if s.had_account:
        refuse.append(Reason("This person already had an account, so they aren't new.", NEW_STEPS))
    if s.same_device and s.same_payment:
        refuse.append(Reason("Same phone and same payment account: one person, two accounts.", NO_FAKES))
    elif s.same_device:
        review.append(
            Reason("Same phone as the person who invited them. It may be a family phone.", NO_FAKES)
        )
    elif s.same_payment:
        review.append(Reason("Pays from the inviter's account. It may be a family card.", NO_FAKES))
    if s.accounts_on_device >= SHARED_DEVICE_REFUSE:
        refuse.append(Reason(f"{s.accounts_on_device} accounts were opened on this phone.", NO_FAKES))
    elif s.accounts_on_device >= SHARED_DEVICE_REVIEW:
        review.append(Reason(f"{s.accounts_on_device} accounts were opened on this phone.", NO_FAKES))
    if refuse:
        return Verdict.REFUSE, tuple(refuse)
    if review:
        return Verdict.REVIEW, tuple(review)
    if s.same_network:
        return Verdict.PAY, (Reason("Same Wi-Fi only. Friends and families share it, so it's fine.", OURS),)
    return Verdict.PAY, (Reason("A new person, on their own phone and payment account.", NEW_STEPS),)


@dataclass(frozen=True, slots=True)
class Split:
    """Where the money from one order goes."""

    kept: Paise  # by Maximize, before rewards
    each: Paise  # to the friend, and the same to the person who invited them

    @property
    def left(self) -> Paise:
        return self.kept - 2 * self.each


def split(amount: Paise, *, room: Paise = EACH_UP_TO, kept_percent: str = KEPT_PERCENT) -> Split:
    """`room` is how much each person can still earn from this referral. Rewards are whole rupees."""
    kept = percent_of(amount, kept_percent)
    half_of_shared = kept * SHARED_PERCENT // 200
    return Split(kept, min(room, half_of_shared // 100 * 100))


@dataclass(frozen=True, slots=True)
class FriendOrder:
    amount: Paise
    ordered_on: date

    @property
    def confirmed_on(self) -> date:
        return self.ordered_on + timedelta(CONFIRMED_AFTER_DAYS)


@dataclass(frozen=True, slots=True)
class Friend:
    id: str
    name: str
    joined_on: date
    orders: tuple[FriendOrder, ...] = ()
    signals: Signals = Signals()
    cleared: bool | None = None  # what the person who looked decided

    @property
    def answer_by(self) -> date:
        return self.joined_on + timedelta(ANSWER_WITHIN_DAYS)


def verdict_on(friend: Friend, today: date) -> Verdict:
    verdict, _ = check(friend.signals)
    if verdict is not Verdict.REVIEW:
        return verdict
    if friend.cleared is not None:
        return Verdict.PAY if friend.cleared else Verdict.REFUSE
    # No answer in time is our fault, not theirs. Rewards come out of money already earned, so it's safe.
    return Verdict.PAY if today > friend.answer_by else Verdict.REVIEW


class Stage(StrEnum):
    JOINED = "joined"
    ORDERED = "ordered"
    EARNING = "earning"
    COMPLETE = "complete"
    CHECKING = "checking"
    REFUSED = "refused"


@dataclass(frozen=True, slots=True)
class Standing:
    """One referral today. `earned` and `waiting` are per person: both get the same."""

    stage: Stage
    earned: Paise = 0
    waiting: Paise = 0
    next_on: date | None = None  # when the next reward is due at the latest
    next_amount: Paise = 0


def standing(friend: Friend, today: date) -> Standing:
    verdict = verdict_on(friend, today)
    if verdict is Verdict.REFUSE:
        return Standing(Stage.REFUSED)
    earned = waiting = next_amount = 0
    next_on: date | None = None
    for order in sorted(friend.orders, key=lambda o: o.ordered_on):
        reward = split(order.amount, room=EACH_UP_TO - earned - waiting).each
        if order.confirmed_on <= today and verdict is Verdict.PAY:
            earned += reward
            continue
        waiting += reward
        if reward and next_on is None:
            next_on, next_amount = order.confirmed_on, reward
    if verdict is Verdict.REVIEW:
        stage = Stage.CHECKING
    elif earned == EACH_UP_TO:
        stage = Stage.COMPLETE
    elif earned:
        stage = Stage.EARNING
    else:
        stage = Stage.ORDERED if friend.orders else Stage.JOINED
    return Standing(stage, earned, waiting, next_on, next_amount)
