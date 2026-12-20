"""The sample user's referrals in words. The Refer page and Max both use this, so they can't disagree."""

from collections.abc import Iterable
from datetime import date, timedelta
from typing import Any

from ..engine.money import format_inr, rupees
from ..engine.referrals import (
    ANSWER_WITHIN_DAYS,
    EACH_UP_TO,
    Friend,
    FriendOrder,
    Signals,
    Stage,
    Standing,
    check,
    standing,
)

HOW_IT_WORKS = (
    "Half of what Maximize keeps on a friend's orders is shared equally by the two of you, until you have "
    f"each had {format_inr(EACH_UP_TO)}. It is paid once the store confirms each order."
)

# For Max. "Half of what Maximize keeps on an order" was retold as half of the order.
HOW_IN_SHORT = (
    f"You and your friend each earn up to {format_inr(EACH_UP_TO)}. A little is added with each order your "
    "friend places, once the store confirms it."
)


def sample_friends(today: date) -> list[Friend]:
    def ago(days: int) -> date:
        return today - timedelta(days)

    return [
        Friend(
            "meera",
            "Meera",
            ago(104),
            (FriendOrder(rupees(6_000), ago(100)), FriendOrder(rupees(4_000), ago(60))),
        ),
        Friend("dev", "Dev", ago(1), signals=Signals(same_device=True, same_network=True)),
        Friend("rohan", "Rohan", ago(6)),
        Friend(
            "kabir",
            "Kabir",
            ago(210),
            (FriendOrder(rupees(8_000), ago(200)), FriendOrder(rupees(6_000), ago(150))),
        ),
    ]


def new_friend(today: date) -> Friend:
    """Joins when the visitor tries the friend's side of the link."""
    return Friend("aisha", "Aisha", today)


def _day(d: date) -> str:
    return f"{d.day} {d:%b}"


def _detail(friend: Friend, s: Standing) -> str:
    """Says what happens next and by when. Never what the friend bought, or why we are checking."""
    due = f"{format_inr(s.next_amount)} each by {_day(s.next_on)} at the latest" if s.next_on else ""
    match s.stage:
        case Stage.JOINED:
            return f"Joined {_day(friend.joined_on)}. No order yet."
        case Stage.ORDERED:
            return f"Has ordered. {due}, once the store confirms it."
        case Stage.EARNING:
            return f"{format_inr(s.earned)} each so far." + (f" Next: {due}." if due else "")
        case Stage.COMPLETE:
            return f"You have each had the full {format_inr(EACH_UP_TO)}."
        case Stage.CHECKING:
            return f"We're checking this one. You'll have an answer by {_day(friend.answer_by)}."
        case Stage.REFUSED:
            return "This one doesn't count as a new person, so there's no reward."


def referral_facts(friends: Iterable[Friend], today: date) -> dict[str, Any]:
    rows, earned, waiting = [], 0, 0
    for friend in friends:
        s = standing(friend, today)
        earned += s.earned
        waiting += s.waiting
        rows.append(
            {
                "id": friend.id,
                "name": friend.name,
                "stage": s.stage.value,
                "detail": _detail(friend, s),
                "earned": format_inr(s.earned),
                "percent_of_limit": s.earned * 100 // EACH_UP_TO,
                "next_on": s.next_on.isoformat() if s.next_on else None,
                "next_day": _day(s.next_on) if s.next_on else None,
            }
        )
    return {
        "earned": format_inr(earned),
        "on_the_way": format_inr(waiting),
        "each_up_to": format_inr(EACH_UP_TO),
        "how_it_works": HOW_IT_WORKS,
        "friends": rows,
    }


def to_review(friends: Iterable[Friend], today: date) -> list[dict[str, Any]]:
    """Maximize's side only: the reasons are never shown to the people being checked."""
    return [
        {
            "id": f.id,
            "name": f.name,
            "answer_by": _day(f.answer_by),
            "reasons": [r.text for r in check(f.signals)[1]],
        }
        for f in friends
        if standing(f, today).stage is Stage.CHECKING
    ]


def summary(facts: dict[str, Any], friend: str | None = None) -> str:
    """What Max says: about one friend, or the next thing that matters."""
    rows = facts["friends"]
    if friend is not None:
        row = next((r for r in rows if r["name"].lower() == friend.lower()), None)
        return (
            f"{row['name']}: {row['detail']}" if row else f"No friend called {friend} joined with your link."
        )
    if not rows:
        return f"Nobody has joined with your link yet. {HOW_IT_WORKS}"
    due = min((r for r in rows if r["next_on"]), key=lambda r: r["next_on"], default=None)
    checking = next((r for r in rows if r["stage"] == Stage.CHECKING), None)
    parts = [f"You've earned {facts['earned']} from referrals."]
    if due:
        parts.append(
            f"{facts['on_the_way']} more is on the way, the next from {due['name']} by {due['next_day']}."
        )
    if checking:
        parts.append(f"{checking['name']}: {checking['detail']}")
    return " ".join(parts)


ANSWER_PROMISE = f"If nobody has answered in {ANSWER_WITHIN_DAYS} days, the friend counts."
