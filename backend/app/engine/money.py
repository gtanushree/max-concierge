"""Money is always held as whole paise (int), so sums never drift. Convert to rupees only for display."""

from decimal import ROUND_HALF_UP, Decimal

type Paise = int
type Number = Decimal | int | str  # never float: binary floats can't hold 19.99 exactly


def rupees(amount: Number) -> Paise:
    """Rupees to paise. Rejects amounts that aren't whole paise (e.g. "19.999")."""
    paise = _decimal(amount) * 100
    if paise != paise.to_integral_value():
        raise ValueError(f"Not a whole number of paise: {amount}")
    return _check(int(paise))


def percent_of(amount: Paise, percent: Number) -> Paise:
    """A percentage (may be fractional, e.g. "1.75") of an amount, rounded half-up to the paisa."""
    pct = _decimal(percent)
    if pct < 0:
        raise ValueError(f"Invalid percent: {percent}")
    exact = Decimal(_check(amount)) * pct / 100
    return int(exact.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def format_inr(amount: Paise) -> str:
    """'₹4,000', '₹1,50,000' or '₹12.50' (Indian digit grouping)."""
    rupee_part, paise_part = divmod(_check(amount), 100)
    text = _group_indian(rupee_part)
    return f"₹{text}" if paise_part == 0 else f"₹{text}.{paise_part:02d}"


def _group_indian(n: int) -> str:
    digits = str(n)
    if len(digits) <= 3:
        return digits
    head, tail = digits[:-3], digits[-3:]
    pairs: list[str] = []
    while len(head) > 2:
        head, pair = head[:-2], head[-2:]
        pairs.insert(0, pair)
    return ",".join([head, *pairs, tail])


def _decimal(value: Number) -> Decimal:
    if isinstance(value, float | bool):
        raise TypeError("Use Decimal, int or str for money, not float")
    result = Decimal(value)
    if not result.is_finite():
        raise ValueError(f"Not a finite number: {value}")
    return result


def _check(paise: int) -> int:
    if isinstance(paise, bool) or not isinstance(paise, int) or paise < 0:
        raise ValueError(f"Invalid paise amount: {paise}")
    return paise
