"""Missing-cashback claims: when to wait, when to file, when it's too late."""

from dataclasses import dataclass
from datetime import date, timedelta
from enum import StrEnum

from .dates import day_of_following_month
from .rules import ClaimDeadline, ClaimWindow, NoClaims, Registry, RuleNotFound, TrackingWindow

# Start filing this many days before the last day, even if tracking could still finish. For a "before the
# 10th" rule that is the 2nd of the month, with a week to spare.
DEFAULT_FILE_EARLY_DAYS = 7


class ClaimStatus(StrEnum):
    TRACKED = "tracked"  # cashback was tracked; nothing to do
    WAITING = "waiting"  # not tracked yet, still normal to wait
    FILE_NOW = "file_now"  # not tracked and it's time to file a claim
    TOO_LATE = "too_late"  # the last day to claim has passed
    NO_CLAIMS = "no_claims"  # the store's terms don't accept claims, so there is nothing to file


@dataclass(frozen=True, slots=True)
class ClaimLimit:
    last_day: date
    rule_id: str


@dataclass(frozen=True, slots=True)
class ClaimAssessment:
    status: ClaimStatus
    tracking_window_ends_on: date
    rule_ids: tuple[str, ...]  # rules this answer used, the deciding one first, so it can be cited
    # The rest is None or empty when the store doesn't accept claims.
    file_from: date | None = None  # first day we suggest filing if the cashback still hasn't tracked
    last_day_to_claim: date | None = None
    days_left: int | None = None  # negative once the last day has passed
    limits: tuple[ClaimLimit, ...] = ()  # every limit that applies, earliest first
    past_first_limit: bool = False  # one limit has passed but another hasn't: file today
    deadline_before_tracking_ends: bool = False  # the last day comes before tracking is sure to finish


def assess_claim(
    registry: Registry,
    *,
    brand: str,
    ordered_on: date,
    today: date,
    tracked: bool,
    file_early_days: int = DEFAULT_FILE_EARLY_DAYS,
) -> ClaimAssessment:
    if today < ordered_on:
        raise ValueError("today is before the order date")
    if file_early_days < 0:
        raise ValueError("file_early_days must be >= 0")

    tracking = registry.find(brand, TrackingWindow)
    if tracking is None:
        raise RuleNotFound(f"Missing tracking window rule for {brand}")
    tracking_rule, tracking_terms = tracking
    tracking_ends = ordered_on + timedelta(tracking_terms.days)

    if refused := registry.find(brand, NoClaims):
        return ClaimAssessment(
            status=ClaimStatus.TRACKED if tracked else ClaimStatus.NO_CLAIMS,
            tracking_window_ends_on=tracking_ends,
            rule_ids=(refused[0].id, tracking_rule.id),
        )

    limits = []
    if deadline := registry.find(brand, ClaimDeadline):
        # "Before the 10th" means the 9th is the last allowed day.
        first_late_day = day_of_following_month(ordered_on, deadline[1].before_day_of_following_month)
        limits.append(ClaimLimit(first_late_day - timedelta(1), deadline[0].id))
    if window := registry.find(brand, ClaimWindow):
        limits.append(ClaimLimit(ordered_on + timedelta(window[1].days), window[0].id))
    if not limits:
        raise RuleNotFound(f"Missing claim deadline rule for {brand}")
    limits.sort(key=lambda limit: limit.last_day)  # stable: on a tie, the deadline stays first

    # Plan around the earliest limit. The monthly deadline is the firm one: the day count doesn't say which
    # date it starts from, so a claim after it but before the monthly deadline may still be in time.
    first = limits[0]
    final = next((limit for limit in limits if deadline and limit.rule_id == deadline[0].id), first)
    past_first = first.last_day < today <= final.last_day
    deciding = first if today <= first.last_day else final

    # Wait out the tracking window, but never so long that fewer than `file_early_days` remain to file.
    latest_start = first.last_day - timedelta(file_early_days)
    file_from = max(ordered_on, min(tracking_ends + timedelta(1), latest_start))

    if tracked:
        status = ClaimStatus.TRACKED
    elif today > final.last_day:
        status = ClaimStatus.TOO_LATE
    elif today >= file_from:
        status = ClaimStatus.FILE_NOW
    else:
        status = ClaimStatus.WAITING

    others = [limit.rule_id for limit in limits if limit is not deciding]
    return ClaimAssessment(
        status=status,
        tracking_window_ends_on=tracking_ends,
        rule_ids=(deciding.rule_id, tracking_rule.id, *others),
        file_from=file_from,
        last_day_to_claim=deciding.last_day,
        days_left=(deciding.last_day - today).days,
        limits=tuple(limits),
        past_first_limit=past_first,
        deadline_before_tracking_ends=deciding.last_day < tracking_ends,
    )
