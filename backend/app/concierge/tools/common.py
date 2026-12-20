"""Helpers the tools share: errors, dates, amounts and how a rule is cited."""

from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from ...engine.money import Paise, format_inr, rupees
from ...engine.rules import Rule

MAX_AMOUNT = rupees(10_000_000)


class ToolError(Exception):
    """A problem Claude should see and explain (bad input, unknown brand). Returned with is_error."""


def full_date(d: date) -> str:
    return f"{d.day} {d:%b %Y}"  # "9 Jan 2027"


def short_date(d: date) -> str:
    """For dates within weeks of today, where saying the year only gets in the way: "9 Jan"."""
    return f"{d.day} {d:%b}"


def whole_rupees(paise: Paise) -> str:
    """For estimates: '₹213', not '₹213.07', which would claim precision we don't have."""
    return format_inr((paise + 50) // 100 * 100)


def rule_facts(rule: Rule) -> dict[str, Any]:
    return {
        "id": rule.id,
        "statement": rule.statement,
        "source": rule.source.label,
        "url": rule.source.url,
        "checked_on": full_date(rule.verified_on),
    }


def parse_rupees(text: str) -> Paise:
    try:
        amount = rupees(Decimal(text.replace(",", "")))
    except (InvalidOperation, ValueError) as e:
        raise ToolError(f"Not a valid rupee amount: {text!r}") from e
    if amount == 0:
        raise ToolError("The amount must be more than zero")
    if amount > MAX_AMOUNT:
        raise ToolError("The amount must be at most ₹1 crore")
    return amount
