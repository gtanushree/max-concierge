"""The part of a tool's answer that is worth saying out loud."""

from typing import Any

from ...account.referrals import HOW_IN_SHORT, summary


def _short(label: str) -> str:
    """The label without its bracketed details, which the card shows."""
    return label.split(" (")[0]


def _saving(option: dict[str, Any]) -> str:
    if option["chance_it_arrives_percent"] is None:
        return f"{_short(option['label'])}, certain saving {option['expected_saving']}"
    # Not the expected saving: that averages in the times it fails, so "₹47 if it arrives" would be wrong.
    up_to = "up to " if "(up to " in option["label"] else ""  # `_short` drops it, and it changes the promise
    return (
        f"{_short(option['label'])}, {up_to}{option['saving_that_may_not_arrive']} cashback if it arrives, "
        f"which is about {option['chance_it_arrives_percent']}% likely"
    )


def _reward(option: dict[str, Any]) -> str:
    return (
        f"{_short(option['label'])}, {option['saving_that_may_not_arrive']} reward if it arrives, "
        f"which is about {option['chance_it_arrives_percent']}% likely"
    )


def say(name: str, facts: dict[str, Any]) -> str:
    """The part worth saying. Given every fact as equals, Claude tried to fit them all into the reply."""
    if name in ("check_missing_cashback", "file_claim"):
        condition = "If the Maximize app does NOT show it as tracked: " if "assumption" in facts else ""
        rule = f" ({facts['rules'][0]['id']})" if facts["rules"] else ""
        return f"{condition}{facts['advice']}{rule}"
    if name == "compare_payment_options":
        best, *rest = facts["best_first"]
        second = f" Second: {_saving(rest[0])}." if rest else ""
        return f"Best: {_saving(best)}.{second} Sample offers."
    if name == "choose_card":
        best, second = facts["best_first"]
        test = (
            " Try a small payment first: its rewards may have changed."
            if best["suggest_small_test_first"]
            else ""
        )
        return f"Best: {_reward(best)}.{test} Second: {_reward(second)}. Sample cards."
    if name == "check_referrals":
        if facts["about"] == "how_it_works":
            return HOW_IN_SHORT
        return summary(facts, facts["asked_about"])
    first, second_rule = facts["rules"][:2]
    return f"{first['statement']} ({first['id']}) {second_rule['statement']} ({second_rule['id']})"
