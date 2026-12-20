"""Ways to pay for an order, and which card to use, ranked by the engine."""

from collections.abc import Callable
from datetime import date
from typing import Any

from ...account.store import Snapshot
from ...engine.money import format_inr
from ...engine.route import RouteOption, rank_routes
from ...engine.rules import Note, Registry, Rule, TrackingWindow, ValidationWindow
from ...engine.seed import store_name
from ..sample_routes import ITEMS, RATES_READ_ON, card_options, depends_on_item, options_for
from .common import ToolError, parse_rupees, rule_facts, short_date, whole_rupees
from .schemas import CardInput, CompareInput


def _ranked(
    options: list[RouteOption], sums: dict[str, str], today: date, rules_for: Callable[[str], list[Rule]]
) -> tuple[list[dict[str, Any]], list[dict[str, str | None]]]:
    """The options best first, and the sum behind each one in words."""
    ranked, why = [], []
    for r in rank_routes(options, today):
        uncertain = r.uncertain_paise > 0
        chance = round(r.estimate.probability * 100) if uncertain else None
        ranked.append(
            {
                "label": r.label,
                "expected_saving": whole_rupees(r.expected_paise),
                "certain_saving": format_inr(r.certain_paise),
                "saving_that_may_not_arrive": format_inr(r.uncertain_paise),
                "chance_it_arrives_percent": chance,
                "confidence": r.estimate.confidence.value if uncertain else None,
                "suggest_small_test_first": r.suggest_small_test,
                "rules": [rule_facts(rule) for rule in rules_for(r.id)],
            }
        )
        text = f"{sums[r.id]}."
        if uncertain:
            text += (
                f" In our sample reports it arrives about {chance}% of the time, "
                f"so we count {whole_rupees(r.expected_paise)}."
            )
        step: dict[str, str | None] = {"text": text, "rule": None}
        why.append(step)
    return ranked, why


def compare_payments(registry: Registry, today: date, user: Snapshot, raw: dict[str, Any]) -> dict[str, Any]:
    args = CompareInput.model_validate(raw)
    brand = args.brand.lower()
    amount = parse_rupees(args.order_amount_rupees)
    if depends_on_item(brand) and args.item not in ITEMS:
        raise ToolError(f"Cashback at {store_name(brand)} depends on the item. Ask what they are buying.")

    options, sums = options_for(brand, args.item, amount, today)
    if not options:
        raise ToolError(f"No payment options on file for {args.brand}")

    on_file = [r for r in registry.all() if r.brand == brand]
    gift_rules = [r for r in on_file if isinstance(r.terms, Note) and "gift card" in r.statement]
    link_rules = [r for r in on_file if isinstance(r.terms, TrackingWindow | ValidationWindow)]
    ranked, why = _ranked(
        options, sums, today, lambda option: link_rules if option == "cashback-link" else gift_rules
    )
    why += [{"text": rule.statement, "rule": rule.id} for rule in gift_rules]
    if len(options) == 1:
        why.append({"text": "No cashback rate is listed for this kind of item.", "rule": None})
    why.append(
        {"text": f"Rates as listed on {RATES_READ_ON}. The reports are made up for this demo.", "rule": None}
    )
    return {
        "data": "SAMPLE - not real offers",
        "store": store_name(brand),
        "order_amount": format_inr(amount),
        "best_first": ranked,
        "why": why,
    }


def choose_card(registry: Registry, today: date, user: Snapshot, raw: dict[str, Any]) -> dict[str, Any]:
    args = CardInput.model_validate(raw)
    brand = args.brand.lower()
    if not any(r.brand == brand for r in registry.all()):
        raise ToolError(f"No gift card on file for {args.brand}")
    amount = parse_rupees(args.gift_card_rupees)
    signals = user.signals
    options, sums = card_options(amount, today, signals.category_changed_on, signals.failed_today)
    ranked, why = _ranked(options, sums, today, lambda _: [])
    if signals.category_changed_on is not None:
        why.append(
            {
                "text": f"Card A payments changed category on {short_date(signals.category_changed_on)}, "
                "so reports from before that count for less.",
                "rule": None,
            }
        )
    if signals.failed_today:
        why.append({"text": f"Card A: {signals.failed_today} failed reports today.", "rule": None})
    why.append({"text": "The cards, rewards and reports are made up for this demo.", "rule": None})
    return {
        "data": "SAMPLE - not real cards",
        "store": store_name(brand),
        "gift_card_value": format_inr(amount),
        "best_first": ranked,
        "why": why,
    }
