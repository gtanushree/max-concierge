"""The rules registry: every rule the engine computes with, each with its source and how we know it."""

from dataclasses import dataclass, field
from datetime import date
from enum import StrEnum
from typing import Literal


class Evidence(StrEnum):
    VERIFIED = "V"  # read from the source ourselves
    SECOND_HAND = "C"  # reported by someone else
    SNIPPET = "S"  # search snippet only
    INFERRED = "I"  # our inference


@dataclass(frozen=True, slots=True)
class ClaimDeadline:
    """A missing-cashback request must be raised strictly before this day of the month after the order."""

    before_day_of_following_month: int
    kind: Literal["claim_deadline"] = field(default="claim_deadline", init=False)

    def __post_init__(self) -> None:
        if not 1 <= self.before_day_of_following_month <= 28:
            raise ValueError("before_day_of_following_month must be 1-28")


@dataclass(frozen=True, slots=True)
class ClaimWindow:
    """A missing-cashback request must be raised within this many days. The terms say "from the date"
    without saying which, so we count from the order: the earliest reading, and the safe one."""

    days: int
    kind: Literal["claim_window"] = field(default="claim_window", init=False)

    def __post_init__(self) -> None:
        if self.days < 1:
            raise ValueError("days must be >= 1")


@dataclass(frozen=True, slots=True)
class NoClaims:
    """The store's terms don't accept missing-cashback claims at all."""

    kind: Literal["no_claims"] = field(default="no_claims", init=False)


@dataclass(frozen=True, slots=True)
class TrackingWindow:
    """An order shows up as tracked within this many days of the order."""

    days: int
    kind: Literal["tracking_window"] = field(default="tracking_window", init=False)

    def __post_init__(self) -> None:
        if self.days < 1:
            raise ValueError("days must be >= 1")


@dataclass(frozen=True, slots=True)
class ValidationWindow:
    """Brand validation takes between min_days and max_days."""

    min_days: int
    max_days: int
    kind: Literal["validation_window"] = field(default="validation_window", init=False)

    def __post_init__(self) -> None:
        if not 0 <= self.min_days <= self.max_days:
            raise ValueError("need 0 <= min_days <= max_days")


@dataclass(frozen=True, slots=True)
class Note:
    """A statement the assistant may quote but the engine does not compute with."""

    kind: Literal["note"] = field(default="note", init=False)


type Terms = ClaimDeadline | ClaimWindow | NoClaims | TrackingWindow | ValidationWindow | Note


@dataclass(frozen=True, slots=True)
class Source:
    label: str
    url: str


@dataclass(frozen=True, slots=True)
class Rule:
    id: str
    brand: str
    statement: str
    terms: Terms
    source: Source
    evidence: Evidence
    verified_on: date
    quote: str | None = None  # the line it was drafted from, for rules a person approved from pasted terms

    def __post_init__(self) -> None:
        if not (self.id.strip() and self.brand.strip() and self.statement.strip()):
            raise ValueError(f"Rule {self.id!r}: id, brand and statement are required")
        if self.quote is None and not self.source.url:
            raise ValueError(f"Rule {self.id}: source needs a url, or the quoted line")
        linked = self.source.url.startswith(("https://", "http://"))
        if not self.source.label.strip() or (self.source.url and not linked):
            raise ValueError(f"Rule {self.id}: source needs a label and an http(s) url")


class RuleNotFound(LookupError):
    pass


class Registry:
    def __init__(self, rules: list[Rule]) -> None:
        self._by_id: dict[str, Rule] = {}
        for rule in rules:
            if rule.id in self._by_id:
                raise ValueError(f"Duplicate rule id: {rule.id}")
            self._by_id[rule.id] = rule

    def get(self, rule_id: str) -> Rule:
        try:
            return self._by_id[rule_id]
        except KeyError:
            raise RuleNotFound(f"Unknown rule: {rule_id}") from None

    def find[T: ClaimDeadline | ClaimWindow | NoClaims | TrackingWindow | ValidationWindow | Note](
        self, brand: str, kind: type[T]
    ) -> tuple[Rule, T] | None:
        """The one rule of this kind for a brand, or None. Two of the same kind is an error, never a guess."""
        matches = [r for r in self._by_id.values() if r.brand == brand and isinstance(r.terms, kind)]
        if len(matches) > 1:
            ids = ", ".join(r.id for r in matches)
            raise ValueError(f"Ambiguous {kind.__name__} rules for {brand}: {ids}")
        if not matches:
            return None
        rule = matches[0]
        assert isinstance(rule.terms, kind)
        return rule, rule.terms

    def all(self) -> list[Rule]:
        return list(self._by_id.values())
