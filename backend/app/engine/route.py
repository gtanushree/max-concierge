"""Adaptive payment-route advice.

Each option has a certain saving (e.g. an instant gift-card discount) and an uncertain one (e.g. a card
reward that depends on how the payment gets categorised). The uncertain part is weighted by how often
it worked recently; older reports count for less, so fresh failures change the advice by themselves.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from .money import Paise

# A report this many days old counts half as much as one from today.
DEFAULT_HALF_LIFE_DAYS = 14
# When something we can see about a payment changes (its category, say), reports from before the change are
# about the old setup. They keep only this share of their weight.
WEIGHT_BEFORE_CHANGE = 0.2


class Confidence(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


@dataclass(frozen=True, slots=True)
class Outcome:
    """One user's report of whether the uncertain reward arrived."""

    on: date
    success: bool


@dataclass(frozen=True, slots=True)
class SuccessEstimate:
    probability: float  # chance the uncertain reward arrives, 0-1
    effective_reports: float  # sum of report weights after ageing
    confidence: Confidence
    newest_report_on: date | None


def estimate_success(
    outcomes: Sequence[Outcome],
    today: date,
    half_life_days: float = DEFAULT_HALF_LIFE_DAYS,
    changed_on: date | None = None,
) -> SuccessEstimate:
    """Recency-weighted success rate from an even prior (Beta(1,1)): no reports gives 50%, low confidence."""
    if half_life_days <= 0:
        raise ValueError("half_life_days must be > 0")

    successes = total = 0.0
    for o in outcomes:
        age = (today - o.on).days
        if age < 0:
            raise ValueError(f"Report dated in the future: {o.on}")
        weight = 0.5 ** (age / half_life_days)
        if changed_on is not None and o.on < changed_on:
            weight *= WEIGHT_BEFORE_CHANGE
        total += weight
        if o.success:
            successes += weight

    if total < 5:
        confidence = Confidence.LOW
    elif total < 20:
        confidence = Confidence.MEDIUM
    else:
        confidence = Confidence.HIGH

    return SuccessEstimate(
        probability=(successes + 1) / (total + 2),
        effective_reports=total,
        confidence=confidence,
        newest_report_on=max((o.on for o in outcomes), default=None),
    )


@dataclass(frozen=True, slots=True)
class RouteOption:
    id: str
    label: str
    certain_paise: Paise
    uncertain_paise: Paise
    outcomes: tuple[Outcome, ...] = ()
    changed_on: date | None = None  # when something about this route last visibly changed

    def __post_init__(self) -> None:
        if self.certain_paise < 0 or self.uncertain_paise < 0:
            raise ValueError(f"Route {self.id}: savings can't be negative")


@dataclass(frozen=True, slots=True)
class RankedRoute:
    id: str
    label: str
    expected_paise: Paise
    certain_paise: Paise
    uncertain_paise: Paise
    estimate: SuccessEstimate
    suggest_small_test: bool  # money depends on thin evidence: try a small payment first


def rank_routes(
    options: Sequence[RouteOption], today: date, half_life_days: float = DEFAULT_HALF_LIFE_DAYS
) -> list[RankedRoute]:
    """Best first: highest expected saving, then the more certain saving, then id for a stable order."""
    ids = [o.id for o in options]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate route ids")

    ranked = []
    for o in options:
        est = estimate_success(o.outcomes, today, half_life_days, o.changed_on)
        ranked.append(
            RankedRoute(
                id=o.id,
                label=o.label,
                # floor(x + 0.5): half-up, unlike round(), which rounds halves to even
                expected_paise=o.certain_paise + math.floor(est.probability * o.uncertain_paise + 0.5),
                certain_paise=o.certain_paise,
                uncertain_paise=o.uncertain_paise,
                estimate=est,
                suggest_small_test=o.uncertain_paise > 0 and est.confidence is Confidence.LOW,
            )
        )
    return sorted(ranked, key=lambda r: (-r.expected_paise, -r.certain_paise, r.id))
