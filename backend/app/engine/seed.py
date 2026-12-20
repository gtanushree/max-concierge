"""Rules read from Maximize's public store pages and the terms linked on them (evidence V).

Add a rule only with a source you have read; tag anything else with the right Evidence. Myntra and Ajio don't
accept missing-cashback claims, so they have no claim deadline here.
"""

from datetime import date

from .rules import (
    ClaimDeadline,
    ClaimWindow,
    Evidence,
    NoClaims,
    Note,
    Rule,
    Source,
    Terms,
    TrackingWindow,
    ValidationWindow,
)

_PAGES = "https://www.maximize.money/earn-max/brands/"
_PAGE_READ_ON = date(2026, 12, 20)

# Name as written to users, and the id of the store's page.
STORES: dict[str, tuple[str, str]] = {
    "flipkart": ("Flipkart", "a2f9c7e5-6d1b-4e83-90a4-8c3b7d152f69"),
    "myntra": ("Myntra", "ca52e965-2d8c-4050-a160-bc29a058ba65"),
    "ajio": ("Ajio", "58c4ee0a-4a95-462c-92cf-8907bb7d6e12"),
    "nykaa": ("Nykaa", "ed3015b3-9088-41d0-9d8c-ba851314e78c"),
    "nykaa fashion": ("Nykaa Fashion", "4d8e2c9a-5b7f-4a61-90f4-3c1d6b8e5729"),
    "tata cliq": ("Tata Cliq", "b69850b3-b44f-4cc8-b8f9-2dda4ea72056"),
    "croma": ("Croma", "9ed3feb3-d311-422e-95b1-e7891fe89cdb"),
    "firstcry": ("FirstCry", "7adb0496-5e90-4458-be21-1559cce1c6f1"),
    "boat": ("boAt", "0c00cc5e-270f-43dc-b771-ed526460afcf"),
}


def store_name(brand: str) -> str:
    return STORES[brand][0] if brand in STORES else brand.title()


def _rules(brand: str, ids: tuple[int, ...], *, claims: bool = True, terms_read: bool = True) -> list[Rule]:
    """One store's rules, most useful first. `terms_read` is False if the page has no terms of its own."""
    name, page = STORES[brand]
    number = iter(ids)

    def rule(statement: str, terms: Terms, where: str) -> Rule:
        return Rule(
            id=f"R-{next(number):03d}",
            brand=brand,
            statement=statement,
            terms=terms,
            source=Source(label=f"Maximize · {name} {where}", url=_PAGES + page),
            evidence=Evidence.VERIFIED,
            verified_on=_PAGE_READ_ON,
        )

    rules = []
    if claims:
        statement = "Raise a missing cashback request before the 10th of the following month."
        rules.append(rule(statement, ClaimDeadline(before_day_of_following_month=10), "page, step 2"))
    else:
        rules.append(rule(f"Missing-cashback claims aren't accepted for {name}.", NoClaims(), "terms"))
    statement = "Returns, cancellations, and gift card payments may not qualify for cashback."
    rules.append(rule(statement, Note(), 'page, "Brand Has the Final Say"'))
    rules.append(rule("Your order is tracked within 30 days.", TrackingWindow(days=30), "page, step 2"))
    rules.append(
        rule(
            "Cashback validation takes 45–90 days as per programme terms.",  # noqa: RUF001 (quoted)
            ValidationWindow(min_days=45, max_days=90),
            "page, step 3",
        )
    )
    if claims and terms_read:
        rules.append(
            rule("If cashback isn't tracked, raise a ticket within 30 days.", ClaimWindow(days=30), "terms")
        )
        rules.append(rule("You can send one claim for a missing reward.", Note(), "terms"))
    return rules


SEED_RULES: list[Rule] = [
    *_rules("flipkart", (201, 202, 203, 204, 205, 206)),
    *_rules("myntra", (115, 114, 88, 89), claims=False),
    *_rules("ajio", (211, 212, 213, 214), claims=False),
    *_rules("nykaa", (221, 222, 223, 224, 225, 226)),
    *_rules("nykaa fashion", (231, 232, 233, 234, 235, 236)),
    *_rules("tata cliq", (241, 242, 243, 244, 245, 246)),
    *_rules("croma", (251, 252, 253, 254), terms_read=False),
    *_rules("firstcry", (261, 262, 263, 264, 265, 266)),
    *_rules("boat", (271, 272, 273, 274, 275, 276)),
]
