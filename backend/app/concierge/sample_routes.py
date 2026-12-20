"""SAMPLE payment options for the demo.

The cashback rates and gift-card discounts are the ones listed on Maximize's public pages on 20 Dec 2026, at
the lower price where a page shows two. They change often and are not live. The reports of whether cashback
arrived are invented, so every comparison is labelled a sample.
"""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from ..engine.money import Paise, format_inr, percent_of, rupees
from ..engine.route import Outcome, RouteOption
from ..engine.seed import store_name

RATES_READ_ON = "20 Dec 2026"

# What the user can be buying. Only some stores' cashback depends on it.
ITEMS: dict[str, str] = {
    "fashion": "Clothes, shoes or accessories",
    "beauty": "Beauty, make-up or personal care",
    "kids": "Kids' clothes, baby care or toys",
    "home": "Home furnishing, decor or kitchen things",
    "electronics": "Electronics such as a laptop, headphones, earbuds, a TV or a watch; not a mobile phone",
    "phone": "A mobile phone",
    "appliances": "Large appliances such as a fridge, AC or washing machine",
    "grocery": "Groceries",
    "books": "Books",
    "other": "Something else that is named",
}
ANY = "any"  # one rate for everything the store sells


@dataclass(frozen=True, slots=True)
class Rate:
    percent: str = "0"
    cap: int | None = None  # most cashback on one order, in rupees
    flat: int | None = None  # a fixed amount in rupees instead of a percentage
    up_to: bool = False  # the page gives only a maximum

    def on(self, amount: Paise) -> Paise:
        if self.flat is not None:
            return min(rupees(self.flat), amount)
        cashback = percent_of(amount, Decimal(self.percent))
        return cashback if self.cap is None else min(cashback, rupees(self.cap))

    def __str__(self) -> str:
        if self.flat is not None:
            return f"flat ₹{self.flat}"
        return f"{'up to ' if self.up_to else ''}{self.percent}%" + (f", max ₹{self.cap}" if self.cap else "")


@dataclass(frozen=True, slots=True)
class SampleStore:
    gift_card: str  # percent off
    cashback: dict[str, Rate]
    returning: bool = False  # new customers get more; these are the returning customer's rates


SAMPLE_STORES: dict[str, SampleStore] = {
    "flipkart": SampleStore(
        "1.96",
        {
            "fashion": Rate("6.7", cap=400),
            "home": Rate("2.2", cap=400),
            "electronics": Rate("2.2", cap=180),
            "appliances": Rate("2.2", cap=180),
            "phone": Rate("0.4", cap=90, up_to=True),
            "grocery": Rate("3.1", cap=400),
            "books": Rate("4", cap=400),
        },
    ),
    "myntra": SampleStore(
        "3.25",
        {
            "fashion": Rate("2", up_to=True),
            "beauty": Rate("4"),
            "kids": Rate("3"),
            "home": Rate("4"),
            "electronics": Rate("1"),
            "other": Rate("1"),
        },
        returning=True,
    ),
    "ajio": SampleStore("7", {ANY: Rate("5")}, returning=True),
    "nykaa": SampleStore("6", {ANY: Rate("5", up_to=True)}),
    "nykaa fashion": SampleStore("6", {ANY: Rate("5.5", up_to=True)}),
    "tata cliq": SampleStore("10", {ANY: Rate("7", up_to=True)}),
    "croma": SampleStore("2.5", {ANY: Rate("3.2", up_to=True)}),
    "firstcry": SampleStore("6", {ANY: Rate(flat=40)}),
    "boat": SampleStore("7", {ANY: Rate("4")}),
}

# (days ago, did the cashback arrive?) Invented.
_REPORTS = (
    (0, False),
    (1, False),
    (1, True),
    (3, True),
    (5, True),
    (8, True),
    (12, True),
    (20, False),
)


def depends_on_item(brand: str) -> bool:
    store = SAMPLE_STORES.get(brand)
    return store is not None and ANY not in store.cashback


def options_for(
    brand: str, item: str, amount: Paise, today: date
) -> tuple[list[RouteOption], dict[str, str]]:
    """The ways to pay, and for each the sum behind it in words. Empty for a store we don't have."""
    store = SAMPLE_STORES.get(brand)
    if store is None:
        return [], {}
    off = percent_of(amount, Decimal(store.gift_card))
    options = [
        RouteOption(
            id="gift-card",
            label=f"Pay by {store_name(brand)} gift card ({store.gift_card}% off)",
            certain_paise=off,
            uncertain_paise=0,
        )
    ]
    sums = {"gift-card": f"{store.gift_card}% off {format_inr(amount)} is {format_inr(off)}, straight away"}
    rate = store.cashback.get(ANY) or store.cashback.get(item)
    if rate is not None:
        cashback = rate.on(amount)
        who = " for returning customers" if store.returning else ""
        options.append(
            RouteOption(
                id="cashback-link",
                label=f"Shop through the Maximize link ({rate} cashback)",
                certain_paise=0,
                uncertain_paise=cashback,
                outcomes=tuple(Outcome(on=today - timedelta(days), success=ok) for days, ok in _REPORTS),
            )
        )
        sums["cashback-link"] = (
            f"{str(rate).capitalize()} cashback{who} on {format_inr(amount)} is {format_inr(cashback)}"
        )
    return options, sums


# --- which card to pay with -------------------------------------------------------------------------------
# Invented cards. Real ones aren't named because their reward on a gift card depends on how the payment is
# categorised, and only Maximize has that data.


@dataclass(frozen=True, slots=True)
class SampleCard:
    id: str
    name: str
    reward: str  # percent
    reports: tuple[tuple[int, bool], ...]  # (days ago, did the reward arrive?)


SAMPLE_CARDS = (
    # 52 reports over 52 days, 41 of them good.
    SampleCard("card-a", "Card A", "5", tuple((2 + i, i % 5 != 1) for i in range(52))),
    SampleCard("card-b", "Card B", "2.5", tuple((1 + 2 * i, True) for i in range(26))),
)


def reward_on(card: SampleCard, amount: Paise) -> Paise:
    return percent_of(amount, Decimal(card.reward))


def expected_cashback(brand: str, item: str | None, amount: Paise) -> Paise | None:
    """What an order at this store should earn, or None if we can't tell the rate."""
    store = SAMPLE_STORES.get(brand)
    rate = store and (store.cashback.get(ANY) or store.cashback.get(item or ""))
    return rate.on(amount) if rate else None


def card_options(
    amount: Paise, today: date, category_changed_on: date | None = None, failed_today: int = 0
) -> tuple[list[RouteOption], dict[str, str]]:
    """The sample cards for one gift-card payment. The simulated change and failures hit only Card A."""
    options, sums = [], {}
    for card in SAMPLE_CARDS:
        reward = reward_on(card, amount)
        reports = [Outcome(on=today - timedelta(days), success=ok) for days, ok in card.reports]
        changed_on = None
        if card.id == "card-a":
            reports += [Outcome(on=today, success=False)] * failed_today
            changed_on = category_changed_on
        options.append(
            RouteOption(
                id=card.id,
                label=f"{card.name} ({card.reward}% reward)",
                certain_paise=0,
                uncertain_paise=reward,
                outcomes=tuple(reports),
                changed_on=changed_on,
            )
        )
        sums[card.id] = f"{card.name}: {card.reward}% of {format_inr(amount)} is {format_inr(reward)}"
    return options, sums
