"""Missing cashback: what to do about an order, and whether its claim can be filed now."""

from datetime import date
from typing import Any

from ...account.store import SavedOrder, Snapshot
from ...engine.claims import ClaimAssessment, ClaimStatus, assess_claim
from ...engine.money import format_inr
from ...engine.rules import Registry, RuleNotFound, TrackingWindow, ValidationWindow
from ...engine.seed import store_name
from .common import ToolError, full_date, rule_facts, short_date
from .schemas import CheckClaimInput, FileClaimInput

SUPPORT_EMAIL = "support@maximize.money"  # where the stores' terms say to send a claim


def _advice(a: ClaimAssessment, store: str, today: date) -> str:
    """The engine's decision as one plain instruction, so nothing is lost when it is put into words."""
    tracking_ends = short_date(a.tracking_window_ends_on)
    if a.status is ClaimStatus.TRACKED:
        return "Nothing to claim: it is tracked. Wait for the store's validation."
    if a.status is ClaimStatus.NO_CLAIMS:
        if today <= a.tracking_window_ends_on:
            return (
                f"Wait: tracking can take until {tracking_ends}. {store}'s terms don't accept "
                "missing-cashback claims, so if it isn't tracked by then, only support in the Maximize app "
                "can help."
            )
        return (
            f"There is no claim to file: {store}'s terms don't accept missing-cashback claims. "
            f"Tracking should have finished by {tracking_ends}, so only support in the Maximize app can help "
            "now."
        )
    assert a.last_day_to_claim is not None and a.file_from is not None
    last, start = short_date(a.last_day_to_claim), short_date(a.file_from)
    if a.status is ClaimStatus.WAITING:
        return f"Wait. If it still isn't tracked on {start}, file a claim that day. Last day: {last}."
    if a.status is ClaimStatus.FILE_NOW:
        when = "today, don't wait any longer" if a.past_first_limit else "now"
        return f"File a missing-cashback claim {when}. Last day: {last}. The message is ready on screen."
    return f"Too late to claim: the last day was {last}. Only support in the Maximize app can help now."


def _why_claim(a: ClaimAssessment, ordered_on: date, tracking_days: int) -> list[dict[str, str | None]]:
    """How the engine got its dates, one step at a time, each with the rule behind it."""
    tracking_id = a.rule_ids[1]
    steps: list[dict[str, str | None]] = [
        {
            "text": f"Ordered {short_date(ordered_on)}. Tracking can take {tracking_days} days, "
            f"so until {short_date(a.tracking_window_ends_on)}.",
            "rule": tracking_id,
        }
    ]
    if not a.limits:
        return [{"text": "This store's terms don't accept claims.", "rule": a.rule_ids[0]}, *steps]
    for limit in a.limits:
        steps.append(
            {"text": f"A claim has to be in by {short_date(limit.last_day)}.", "rule": limit.rule_id}
        )
    if len(a.limits) > 1 and a.limits[0].last_day != a.limits[-1].last_day:
        steps.append({"text": "We plan around the earlier day, to be safe.", "rule": None})
    if a.file_from is not None and a.status in (ClaimStatus.WAITING, ClaimStatus.FILE_NOW):
        steps.append(
            {
                "text": f"We suggest filing from {short_date(a.file_from)}, so there is time to spare. "
                "That is our advice, not a store rule.",
                "rule": None,
            }
        )
    return steps


def _saved_order_facts(order: SavedOrder) -> dict[str, Any]:
    return {"id": order.id, "number": order.number, "amount": format_inr(order.amount)}


def _already_claimed(registry: Registry, today: date, order: SavedOrder) -> dict[str, Any]:
    assert order.claimed_on is not None
    store, sent = store_name(order.brand), short_date(order.claimed_on)
    rules = [r for r in registry.all() if r.brand == order.brand and "one claim" in r.statement]
    return {
        "store": store,
        "today": short_date(today),
        "ordered_on": short_date(order.ordered_on),
        "status": "claimed",
        "advice": f"The claim for this {store} order went in on {sent}. Nothing more to do until they reply.",
        "claimed_on": sent,
        "order": _saved_order_facts(order),
        "rules": [rule_facts(r) for r in rules],
        "why": [{"text": f"You sent this claim on {sent}.", "rule": None}]
        + [{"text": r.statement, "rule": r.id} for r in rules],
    }


def check_claim(registry: Registry, today: date, user: Snapshot, raw: dict[str, Any]) -> dict[str, Any]:
    args = CheckClaimInput.model_validate(raw)
    brand = args.brand.lower()
    order = user.order_for(brand, None if args.ordered_on == "saved" else args.ordered_on)
    if args.ordered_on != "saved":
        ordered_on = args.ordered_on
    elif order is not None:
        ordered_on = order.ordered_on
    else:
        raise ToolError(f"No saved {store_name(brand)} order. Ask the user for the order date.")
    # What the user says they see in the app wins over our copy.
    if order is not None and order.claimed_on is not None and args.tracked != "yes":
        return _already_claimed(registry, today, order)
    tracked = args.tracked == "yes" or (args.tracked == "not_said" and order is not None and order.tracked)
    try:
        a = assess_claim(registry, brand=brand, ordered_on=ordered_on, today=today, tracked=tracked)
    except (RuleNotFound, ValueError) as e:
        raise ToolError(str(e)) from e
    store = store_name(brand)
    facts: dict[str, Any] = {
        "store": store,
        "today": short_date(today),
        "ordered_on": short_date(ordered_on),
        "status": a.status.value,
        "advice": _advice(a, store, today),
    }
    if order is not None:
        facts["order"] = _saved_order_facts(order)
        if a.status is ClaimStatus.FILE_NOW and a.last_day_to_claim is not None:
            facts["advice"] = (
                f"Your {store} order of {facts['order']['amount']} from {facts['ordered_on']} isn't tracked. "
                f"Last day to claim: {short_date(a.last_day_to_claim)}. The claim is ready: just tell me "
                "and I'll file it for you."
            )
        elif a.status is ClaimStatus.WAITING:
            facts["advice"] = f"Your {store} order is saved. {facts['advice']}"
    if a.status is ClaimStatus.TRACKED:
        # No claim, so no claim dates: they would only invite a deadline that doesn't apply. What's left is
        # how long validation takes.
        validation = registry.find(brand, ValidationWindow)
        facts["rules"] = [rule_facts(validation[0])] if validation else []
        facts["why"] = [{"text": "A tracked order needs no claim. What's left is validation.", "rule": None}]
        return facts

    tracking = registry.find(brand, TrackingWindow)
    assert tracking is not None  # assess_claim needs it too
    # Say what each rule means for this order, not its wording: "before the 10th" was retold as "the 10th".
    meaning = {limit.rule_id: f"A claim has to be in by {short_date(limit.last_day)}" for limit in a.limits}
    meaning[tracking[0].id] = (
        f"Tracking for this order can take until {short_date(a.tracking_window_ends_on)}"
    )
    facts["tracking_can_take_until"] = short_date(a.tracking_window_ends_on)
    facts["tracking_over"] = today > a.tracking_window_ends_on
    facts["rules"] = [
        rule_facts(rule) | {"statement": meaning.get(rid, rule.statement)}
        for rid in a.rule_ids
        for rule in [registry.get(rid)]
    ]
    facts["why"] = _why_claim(a, ordered_on, tracking[1].days)
    if args.tracked == "not_said" and order is None:
        facts["assumption"] = (
            "The user hasn't said whether the app shows this as tracked. This answer holds only if it is NOT "
            "tracked; if it is, there is no claim to file."
        )
    if a.last_day_to_claim is None or a.file_from is None:
        return facts
    facts |= {
        "last_day_to_claim": short_date(a.last_day_to_claim),
        "if_still_not_tracked_file_from": short_date(a.file_from),
        "deadline_before_tracking_ends": a.deadline_before_tracking_ends,
        "days_left_to_claim": a.days_left,
        "last_day_iso": a.last_day_to_claim.isoformat(),  # backs the year, should the reply mention it
    }
    if a.status in (ClaimStatus.WAITING, ClaimStatus.FILE_NOW):
        facts["claim_kit"] = {
            "send_to": SUPPORT_EMAIL,
            "ordered_on": full_date(ordered_on),
            "one_claim_only": any("one claim" in r.statement for r in registry.all() if r.brand == brand),
        }
    return facts


def claim_to_file(registry: Registry, today: date, user: Snapshot, raw: dict[str, Any]) -> dict[str, Any]:
    """The same answer as a check. If the claim can go in now, `claim_to_read_back` takes it from there."""
    args = FileClaimInput.model_validate(raw)
    return check_claim(registry, today, user, raw | {"brand": args.brand, "tracked": "not_said"})


def claim_to_read_back(name: str, facts: dict[str, Any] | None) -> dict[str, str] | None:
    """The saved order a claim can be filed for right now: its id, and the words for `LINES`."""
    if name not in ("check_missing_cashback", "file_claim") or not facts:
        return None
    if facts["status"] != ClaimStatus.FILE_NOW.value or "order" not in facts:
        return None
    order = facts["order"]
    return {
        "id": order["id"],
        "store": facts["store"],
        "amount": order["amount"],
        "date": facts["ordered_on"],
    }
