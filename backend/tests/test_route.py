from datetime import date, timedelta

import pytest

from app.engine.money import rupees
from app.engine.route import Confidence, Outcome, RouteOption, estimate_success, rank_routes

TODAY = date(2026, 12, 19)


def reports(count: int, success: bool, days_ago: int = 0) -> tuple[Outcome, ...]:
    return tuple(Outcome(on=TODAY - timedelta(days_ago), success=success) for _ in range(count))


def gift_card(outcomes: tuple[Outcome, ...]) -> RouteOption:
    # ₹4,000 order: 4.5% off now (certain) + 5% card reward (uncertain)
    return RouteOption(
        id="gift-card-hdfc",
        label="Gift card + HDFC Millennia",
        certain_paise=rupees(180),
        uncertain_paise=rupees(200),
        outcomes=outcomes,
    )


FLAT = RouteOption(id="flat", label="Flat ₹300 off", certain_paise=rupees(300), uncertain_paise=0)


def test_no_reports_means_even_odds_and_low_confidence() -> None:
    e = estimate_success((), TODAY)
    assert e.probability == 0.5
    assert e.effective_reports == 0
    assert e.confidence is Confidence.LOW
    assert e.newest_report_on is None


def test_todays_reports_count_in_full() -> None:
    e = estimate_success(reports(41, True) + reports(11, False), TODAY)
    assert e.probability == pytest.approx(42 / 54)
    assert e.effective_reports == 52
    assert e.confidence is Confidence.HIGH


def test_a_report_loses_half_its_weight_every_half_life() -> None:
    e = estimate_success(reports(1, True, days_ago=14), TODAY)
    assert e.effective_reports == pytest.approx(0.5)
    assert e.probability == pytest.approx(1.5 / 2.5)


def test_a_fresh_failure_counts_more_than_an_old_one() -> None:
    fresh = estimate_success(reports(1, False, 0), TODAY)
    old = estimate_success(reports(1, False, 28), TODAY)
    assert fresh.probability < old.probability


def test_rejects_future_reports_and_bad_half_life() -> None:
    with pytest.raises(ValueError, match="future"):
        estimate_success(reports(1, True, days_ago=-1), TODAY)
    with pytest.raises(ValueError):
        estimate_success((), TODAY, half_life_days=0)


def test_prefers_gift_card_while_the_card_reward_keeps_working() -> None:
    best = rank_routes([FLAT, gift_card(reports(41, True) + reports(11, False))], TODAY)[0]
    assert best.id == "gift-card-hdfc"
    assert best.expected_paise == rupees(180) + round(42 / 54 * rupees(200))


def test_switches_by_itself_when_fresh_failures_arrive() -> None:
    history = reports(41, True) + reports(11, False) + reports(20, False)
    assert rank_routes([FLAT, gift_card(history)], TODAY)[0].id == "flat"


def test_suggests_a_small_test_only_when_money_rides_on_thin_evidence() -> None:
    by_id = {r.id: r for r in rank_routes([gift_card(()), FLAT], TODAY)}
    assert by_id["gift-card-hdfc"].suggest_small_test is True
    assert by_id["flat"].suggest_small_test is False


def test_ties_go_to_the_more_certain_saving() -> None:
    certain = RouteOption(id="z-certain", label="Certain", certain_paise=rupees(200), uncertain_paise=0)
    gamble = RouteOption(id="a-gamble", label="Gamble", certain_paise=0, uncertain_paise=rupees(400))
    assert [r.id for r in rank_routes([gamble, certain], TODAY)] == ["z-certain", "a-gamble"]


def test_expected_saving_rounds_half_up() -> None:
    # 50% of 1 paisa = 0.5 -> 1 (Python's round() would give 0)
    odd = RouteOption(id="odd", label="Odd", certain_paise=0, uncertain_paise=1)
    assert rank_routes([odd], TODAY)[0].expected_paise == 1


def test_rejects_duplicate_ids_and_negative_savings() -> None:
    with pytest.raises(ValueError, match="Duplicate"):
        rank_routes([FLAT, FLAT], TODAY)
    with pytest.raises(ValueError):
        RouteOption(id="x", label="x", certain_paise=-1, uncertain_paise=0)
