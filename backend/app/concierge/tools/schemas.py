"""What Claude is told about each tool, and the shape of each tool's input."""

from datetime import date
from typing import Any, Literal

from anthropic.types import ToolParam
from pydantic import BaseModel, ConfigDict

from ..sample_routes import ITEMS


def _brand_schema() -> dict[str, Any]:
    return {"type": "string", "description": "Store name in lower case, e.g. 'flipkart' or 'tata cliq'."}


TOOLS: list[ToolParam] = [
    {
        "name": "check_missing_cashback",
        "description": (
            "Work out whether a user should wait, file a missing-cashback claim now, or is too late, "
            "and the last day to claim. Use whenever the user asks about cashback that hasn't shown up. "
            "Returns dates, days left and the rules used."
        ),
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "brand": _brand_schema(),
                "ordered_on": {
                    "type": "string",
                    "description": (
                        "Order date as YYYY-MM-DD, or 'saved' if the user hasn't given one: that looks up "
                        "the order saved in their account, if there is one."
                    ),
                },
                "tracked": {
                    "type": "string",
                    "enum": ["yes", "no", "not_said"],
                    "description": (
                        "Whether the user said the app shows this cashback as tracked. Use not_said unless "
                        "they said so either way; 'the cashback hasn't come' alone is not_said. "
                        "No need to ask."
                    ),
                },
            },
            "required": ["brand", "ordered_on", "tracked"],
            "additionalProperties": False,
        },
    },
    {
        "name": "file_claim",
        "description": (
            "Use only when the user asks you to file, submit or send the missing-cashback claim for them. "
            "It doesn't file anything: it finds the saved order, and the app then reads the claim back and "
            "asks the user to say yes."
        ),
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "brand": _brand_schema(),
                "ordered_on": {
                    "type": "string",
                    "description": "Order date as YYYY-MM-DD if the user named one, else 'saved'.",
                },
            },
            "required": ["brand", "ordered_on"],
            "additionalProperties": False,
        },
    },
    {
        "name": "compare_payment_options",
        "description": (
            "Rank the ways to pay for an order at a store by expected saving, with how sure we are. "
            "Use when the user asks how to pay, which option saves more, or gift card vs cashback. "
            "Results are SAMPLE data in this demo; say so."
        ),
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "brand": _brand_schema(),
                "order_amount_rupees": {
                    "type": "string",
                    "description": "Order amount in rupees as digits, e.g. '4000' or '1999.50'.",
                },
                "item": {
                    "type": "string",
                    "enum": [*ITEMS, "not_said"],
                    "description": "What the user is buying, or not_said.",
                },
            },
            "required": ["brand", "order_amount_rupees", "item"],
            "additionalProperties": False,
        },
    },
    {
        "name": "choose_card",
        "description": (
            "Rank the user's cards for buying one store's gift card on Maximize, by the reward we expect. "
            "Use when the user asks which card to pay with. Results are SAMPLE data in this demo; say so."
        ),
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "brand": _brand_schema(),
                "gift_card_rupees": {
                    "type": "string",
                    "description": "Gift card value in rupees as digits, e.g. '20000'.",
                },
            },
            "required": ["brand", "gift_card_rupees"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_store_rules",
        "description": (
            "List the cashback rules we hold for a store, each with its source and the date it was checked. "
            "Use when the user asks what the rules are or where a rule comes from."
        ),
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {"brand": _brand_schema()},
            "required": ["brand"],
            "additionalProperties": False,
        },
    },
    {
        "name": "check_referrals",
        "description": (
            "Look up the user's referrals: friends who joined with their link, rewards earned and on the "
            "way, when the next one is due, and how the referral programme works. Use for any question about "
            "referring or inviting friends."
        ),
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "friend": {"type": "string", "description": "The friend's name if one is named, else 'all'."},
                "about": {
                    "type": "string",
                    "enum": ["status", "how_it_works"],
                    "description": "how_it_works for what referring pays in general, else status.",
                },
            },
            "required": ["friend", "about"],
            "additionalProperties": False,
        },
    },
]


# Validated again here, even though strict mode should guarantee the shape.


class _Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class CheckClaimInput(_Input):
    brand: str
    ordered_on: date | Literal["saved"]
    tracked: Literal["yes", "no", "not_said"]


class FileClaimInput(_Input):
    brand: str
    ordered_on: date | Literal["saved"]


class CompareInput(_Input):
    brand: str
    order_amount_rupees: str
    item: str = "not_said"


class CardInput(_Input):
    brand: str
    gift_card_rupees: str


class RulesInput(_Input):
    brand: str


class ReferralsInput(_Input):
    friend: str = "all"
    about: Literal["status", "how_it_works"] = "status"
