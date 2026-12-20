from dataclasses import replace
from datetime import date, timedelta

import pytest

from app.engine.claims import ClaimAssessment, ClaimStatus, assess_claim
from app.engine.dates import day_of_following_month
from app.engine.rules import (
    ClaimDeadline,
    Registry,
    RuleNotFound,
    Source,
    TrackingWindow,
    ValidationWindow,
)
from app.engine.seed import SEED_RULES, STORES

registry = Registry(SEED_RULES)


def flipkart(ordered_on: str, today: str, tracked: bool = False):  # type: ignore[no-untyped-def]
    return assess_claim(
        registry,
        brand="flipkart",
        ordered_on=date.fromisoformat(ordered_on),
        today=date.fromisoformat(today),
        tracked=tracked,
    )


# --- registry ---------------------------------------------------------------


def test_seed_rules_load_with_sources() -> None:
    assert len(registry.all()) == len(SEED_RULES)
    assert registry.get("R-201").source.url.startswith("https://www.maximize.money/")


def test_registry_rejects_bad_rules() -> None:
    base = SEED_RULES[0]
    with pytest.raises(ValueError, match="Duplicate"):
        Registry([base, base])
    with pytest.raises(ValueError, match="source"):
        replace(base, source=Source(label="x", url="not a url"))
    with pytest.raises(ValueError):
        ClaimDeadline(before_day_of_following_month=31)
    with pytest.raises(ValueError):
        ValidationWindow(min_days=90, max_days=45)
    with pytest.raises(ValueError):
        TrackingWindow(days=0)


def test_registry_refuses_to_guess_between_two_rules_of_one_kind() -> None:
    two = Registry([SEED_RULES[0], replace(SEED_RULES[0], id="R-999")])
    with pytest.raises(ValueError, match="Ambiguous"):
        two.find("flipkart", ClaimDeadline)


def test_unknown_rule_fails_loudly() -> None:
    with pytest.raises(RuleNotFound):
        registry.get("R-000")


# --- claims -------------------------------------------------------------------


def test_before_the_10th_means_the_9th_and_comes_before_tracking_ends() -> None:
    a = flipkart("2026-12-19", "2026-12-22")
    assert a.last_day_to_claim == date(2027, 1, 9)
    assert a.tracking_window_ends_on == date(2027, 1, 18)
    assert a.deadline_before_tracking_ends is True
    assert a.status is ClaimStatus.WAITING
    assert a.days_left == 18
    assert a.rule_ids == ("R-201", "R-203", "R-205")


def test_files_early_when_the_deadline_comes_before_tracking_ends() -> None:
    assert flipkart("2026-12-19", "2027-01-01").status is ClaimStatus.WAITING
    assert flipkart("2026-12-19", "2027-01-02").status is ClaimStatus.FILE_NOW  # 7 days before the 9th
    assert flipkart("2026-12-19", "2027-01-09").status is ClaimStatus.FILE_NOW  # last day


def test_too_late_from_the_10th() -> None:
    a = flipkart("2026-12-19", "2027-01-10")
    assert a.status is ClaimStatus.TOO_LATE
    assert a.days_left == -1


def croma(ordered_on: str, today: str) -> ClaimAssessment:
    """Croma has only the monthly deadline: its page links no terms with a day count."""
    on, now = date.fromisoformat(ordered_on), date.fromisoformat(today)
    return assess_claim(registry, brand="croma", ordered_on=on, today=now, tracked=False)


def test_waits_out_tracking_when_there_is_time() -> None:
    assert croma("2026-12-01", "2026-12-31").deadline_before_tracking_ends is False
    assert croma("2026-12-01", "2026-12-31").status is ClaimStatus.WAITING
    assert croma("2026-12-01", "2027-01-01").status is ClaimStatus.FILE_NOW


def test_the_earlier_of_two_limits_decides() -> None:
    a = flipkart("2026-12-01", "2026-12-20")  # 30 days end on 31 Dec, before the monthly 9 Jan
    assert a.last_day_to_claim == date(2026, 12, 31) and a.file_from == date(2026, 12, 24)
    assert a.rule_ids[0] == "R-205"


def test_after_the_day_count_a_claim_is_urgent_but_not_too_late() -> None:
    a = flipkart("2026-12-01", "2027-01-05")
    assert a.status is ClaimStatus.FILE_NOW and a.past_first_limit
    assert a.last_day_to_claim == date(2027, 1, 9) and a.rule_ids[0] == "R-201"
    assert flipkart("2026-12-01", "2027-01-10").status is ClaimStatus.TOO_LATE


def test_the_day_count_never_extends_the_monthly_deadline() -> None:
    a = flipkart("2026-11-12", "2026-12-11")  # day 29, but the 9th has passed
    assert a.status is ClaimStatus.TOO_LATE and a.last_day_to_claim == date(2026, 12, 9)


@pytest.mark.parametrize("brand", ["myntra", "ajio"])
def test_stores_that_accept_no_claims_never_get_a_claim_date(brand: str) -> None:
    for today in (date(2026, 12, 20), date(2027, 1, 5), date(2027, 3, 1)):
        a = assess_claim(registry, brand=brand, ordered_on=date(2026, 12, 10), today=today, tracked=False)
        assert a.status is ClaimStatus.NO_CLAIMS
        assert (a.file_from, a.last_day_to_claim, a.days_left, a.limits) == (None, None, None, ())


def test_every_store_can_be_assessed_and_is_sourced() -> None:
    day = date(2026, 12, 10)
    for brand, (_, page) in STORES.items():
        assert assess_claim(registry, brand=brand, ordered_on=day, today=day, tracked=False).rule_ids
        assert all(r.source.url.endswith(page) for r in registry.all() if r.brand == brand)


def test_every_order_date_leaves_at_least_a_week_to_file() -> None:
    for offset in range(365):
        ordered = date(2026, 1, 1) + timedelta(offset)
        a = flipkart(ordered.isoformat(), ordered.isoformat())
        assert a.last_day_to_claim - a.file_from >= timedelta(7), ordered


def test_files_a_week_early_when_tracking_ends_just_before_the_deadline() -> None:
    # Found in the live test: tracking ends on 9 Jan, which is also the last day to claim.
    assert flipkart("2026-12-10", "2027-01-01").status is ClaimStatus.WAITING
    a = flipkart("2026-12-10", "2027-01-02")
    assert a.last_day_to_claim == a.tracking_window_ends_on == date(2027, 1, 9)
    assert a.status is ClaimStatus.FILE_NOW


def test_tracked_orders_are_done_even_after_the_deadline() -> None:
    assert flipkart("2026-12-19", "2027-02-01", tracked=True).status is ClaimStatus.TRACKED


def test_rejects_impossible_input_instead_of_guessing() -> None:
    with pytest.raises(ValueError, match="before the order"):
        flipkart("2026-12-19", "2026-12-18")
    with pytest.raises(RuleNotFound):
        assess_claim(
            registry, brand="amazon", ordered_on=date(2026, 12, 19), today=date(2026, 12, 20), tracked=False
        )
    with pytest.raises(ValueError):
        assess_claim(
            registry,
            brand="flipkart",
            ordered_on=date(2026, 12, 19),
            today=date(2026, 12, 20),
            tracked=False,
            file_early_days=-1,
        )


def test_suggested_filing_day_is_early_in_the_next_month() -> None:
    registry = Registry(SEED_RULES)
    for n in range(366):
        ordered = date(2026, 1, 1) + timedelta(n)
        a = assess_claim(registry, brand="flipkart", ordered_on=ordered, today=ordered, tracked=False)
        assert a.file_from and a.file_from < day_of_following_month(ordered, 5), ordered
