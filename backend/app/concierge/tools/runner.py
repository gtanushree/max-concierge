"""Runs one tool call: validate the input, ask the engine, return facts ready to be said."""

import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Any

from pydantic import ValidationError

from ...account.store import Snapshot
from ...engine.rules import Registry
from .claims import check_claim, claim_to_file
from .common import ToolError
from .lookups import referrals, store_rules
from .payments import choose_card, compare_payments
from .schemas import TOOLS
from .wording import say

_HANDLERS: dict[str, Callable[[Registry, date, Snapshot, dict[str, Any]], dict[str, Any]]] = {
    "check_missing_cashback": check_claim,
    "file_claim": claim_to_file,
    "compare_payment_options": compare_payments,
    "choose_card": choose_card,
    "get_store_rules": store_rules,
    "check_referrals": referrals,
}
assert set(_HANDLERS) == {t["name"] for t in TOOLS}, "every tool needs a handler"


@dataclass(frozen=True, slots=True)
class ToolResult:
    text: str  # what Claude reads
    facts: dict[str, Any] | None = None  # what the screen draws; None when the call failed

    @property
    def is_error(self) -> bool:
        return self.facts is None


def run_tool(
    registry: Registry, today: date, name: str, raw_input: object, user: Snapshot | None = None
) -> ToolResult:
    """Run one tool call. Never raises for bad input."""
    handler = _HANDLERS.get(name)
    if handler is None:
        return ToolResult(f"Unknown tool: {name}")
    if not isinstance(raw_input, dict):
        return ToolResult("Tool input must be an object")
    try:
        facts = handler(registry, today, user or Snapshot(), raw_input)
    except ValidationError as e:
        return ToolResult(f"Invalid input: {e.errors(include_url=False)}")
    except ToolError as e:
        return ToolResult(str(e))
    # `why` and the claim kit are for the screen. With them here, or with the rules behind each way to pay,
    # Claude explained them and left out part of the answer.
    background = {k: v for k, v in facts.items() if k not in ("why", "claim_kit")}
    if "best_first" in facts:
        options = [{k: v for k, v in o.items() if k != "rules"} for o in facts["best_first"]]
        background["best_first"] = options
    result = {"say": say(name, facts), "only_if_asked": background}
    return ToolResult(json.dumps(result, ensure_ascii=False), facts)
