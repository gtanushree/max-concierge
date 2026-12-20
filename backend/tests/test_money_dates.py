from datetime import date
from decimal import Decimal

import pytest

from app.engine.dates import day_of_following_month
from app.engine.money import format_inr, percent_of, rupees


def test_rupees_are_held_as_whole_paise() -> None:
    assert rupees(4000) == 400_000
    assert rupees("19.99") == 1999
    assert rupees(Decimal("0.01")) == 1


def test_rupees_rejects_floats_fractions_of_paise_and_negatives() -> None:
    with pytest.raises(TypeError):
        rupees(19.99)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        rupees("19.999")
    with pytest.raises(ValueError):
        rupees(-1)
    with pytest.raises(ValueError):
        rupees("NaN")


def test_percent_of_rounds_half_up_to_the_paisa() -> None:
    assert percent_of(rupees(4000), "4.5") == rupees(180)
    assert percent_of(1999, "1.75") == 35  # 34.9825 -> 35
    assert percent_of(250, 1) == 3  # 2.5 -> 3 (half-up, not to even)
    with pytest.raises(ValueError):
        percent_of(100, -1)


def test_format_inr_uses_indian_grouping_and_shows_paise_only_when_present() -> None:
    assert format_inr(0) == "₹0"
    assert format_inr(rupees(999)) == "₹999"
    assert format_inr(rupees(4000)) == "₹4,000"
    assert format_inr(rupees(150000)) == "₹1,50,000"
    assert format_inr(rupees(12345678)) == "₹1,23,45,678"
    assert format_inr(1250) == "₹12.50"
    assert format_inr(5) == "₹0.05"
    with pytest.raises(ValueError):
        format_inr(-1)


def test_day_of_following_month_crosses_the_year() -> None:
    assert day_of_following_month(date(2026, 12, 19), 10) == date(2027, 1, 10)
    assert day_of_following_month(date(2027, 1, 31), 10) == date(2027, 2, 10)
    with pytest.raises(ValueError):
        day_of_following_month(date(2027, 1, 31), 31)
