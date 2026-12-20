"""Store rules and referrals, as they are on file."""

from datetime import date
from typing import Any

from ...account.referrals import referral_facts
from ...account.store import Snapshot
from ...engine.rules import ClaimDeadline, ClaimWindow, NoClaims, Registry
from ...engine.seed import store_name
from .common import ToolError, rule_facts
from .schemas import ReferralsInput, RulesInput


def store_rules(registry: Registry, today: date, user: Snapshot, raw: dict[str, Any]) -> dict[str, Any]:
    args = RulesInput.model_validate(raw)
    brand = args.brand.lower()
    # Every limit on claiming comes first: the reply only has room for the first two rules.
    rules = [r for r in registry.all() if r.brand == brand]
    rules.sort(key=lambda r: not isinstance(r.terms, ClaimDeadline | ClaimWindow | NoClaims))
    if not rules:
        raise ToolError(f"No rules on file for {args.brand}")
    return {"store": store_name(brand), "rules": [rule_facts(r) for r in rules]}


def referrals(registry: Registry, today: date, user: Snapshot, raw: dict[str, Any]) -> dict[str, Any]:
    args = ReferralsInput.model_validate(raw)
    asked = None if args.friend.lower() == "all" else args.friend
    facts = referral_facts(user.friends, today)
    return facts | {"asked_about": asked, "about": args.about}
