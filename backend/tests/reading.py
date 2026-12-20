"""The parsers' answers with "unclear" read as none, which is all most tests care about."""

from datetime import date

from app.concierge.extract import UNCLEAR, read_amount, read_order_date


def order_date(text: str, today: date) -> date | None:
    """The one order date named, not after today. None if there's none, several, or it's invalid."""
    found = read_order_date(text, today)
    return None if found == UNCLEAR else found


def amount_rupees(text: str, *, bare_number: bool = False) -> str | None:
    """The one rupee amount the message names, as a plain string like '4000' or '1999.5'. None otherwise."""
    found = read_amount(text, bare_number=bare_number)
    return None if found == UNCLEAR else found
