"""Fast path: Jev decides what the user wants, code reads the values, the engine answers.

One Jev call asks four questions in parallel: the intent, the store, what the user said about whether the
cashback tracked, and what they are buying. We act only on confident answers (top probability >= 0.67,
TypeSafe's suggested starting point) and only when the parser found every value the engine needs. If just one
value is missing we ask for it with a fixed line. Everything else falls back to the Claude tool loop. Jev
failing never breaks the chat.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Literal

from ..account.store import Snapshot
from ..engine.rules import Registry
from ..engine.seed import STORES, store_name
from .extract import UNCLEAR, read_amount, read_order_date
from .indic import says_not_tracked
from .intents import (
    INTENTS,
    ITEM_OPTIONS,
    LINE_FOR_INTENT,
    NO_STORE,
    NOT_SAID,
    OTHER_STORE,
    TOOL_FOR_INTENT,
    TRACKED,
)
from .jev import JevClient, JevError, choice, parse_choice
from .lines import LineName
from .sample_routes import depends_on_item

# Act on a choice only at or above this probability (TypeSafe: below 0.67 the pick is wrong 1 time in 3+).
ACT_AT = 0.67
# Turning a user away is worse than an extra Claude call, so fixed replies need much more certainty.
DECLINE_AT = 0.9
# Below this, treat "is it tracked?" as not said; the answer then covers both cases instead of assuming.
TRACKED_AT = 0.8


@dataclass(frozen=True, slots=True)
class Route:
    kind: Literal["answer", "line", "fallback"]
    reason: str  # for the trace, e.g. "intent=store_rules p=0.97; store=myntra p=0.95"
    tool: str | None = None
    args: dict[str, Any] = field(default_factory=dict)
    line: LineName | None = None  # the fixed line to say, when kind is "line"

    @property
    def asks(self) -> bool:
        """The line asks the user for a missing detail."""
        return self.line in ("ask_store", "ask_date", "ask_amount", "ask_item")


class JevRouter:
    def __init__(self, jev: JevClient, registry: Registry) -> None:
        self._jev = jev
        self._stores = {
            **{
                brand: f"The store {store_name(brand)}" for brand in sorted({r.brand for r in registry.all()})
            },
            OTHER_STORE: "A store not listed here",
            NO_STORE: "No store is named in the messages",
        }

    def route(self, latest: str, earlier: Sequence[str], today: date, user: Snapshot | None = None) -> Route:
        """`earlier` holds the user's previous messages in this conversation, oldest first."""
        user = user or Snapshot()
        questions = {
            "intent": choice("What is the user asking about in their latest message?", INTENTS),
            "store": choice("Which store is the user talking about?", self._stores),
            "tracked": choice(
                "Which case is the user talking about: the app shows the order or cashback as tracked, or "
                "not? Their latest message counts most.",
                TRACKED,
            ),
            "item": choice("What is the user buying?", ITEM_OPTIONS),
        }
        state = {"latest_message": latest, "earlier_messages_from_user": list(earlier[-3:])}
        try:
            answers = self._jev.ask(state, questions)
            intent = parse_choice(answers["intent"], INTENTS)
            store = parse_choice(answers["store"], self._stores)
            tracked = parse_choice(answers["tracked"], TRACKED)
            item = parse_choice(answers["item"], ITEM_OPTIONS)
        except JevError as e:
            return Route("fallback", f"jev unavailable: {e}")

        reason = (
            f"intent={intent.choice} p={intent.probability:.2f}; "
            f"store={store.choice} p={store.probability:.2f}"
        )
        if intent.choice in LINE_FOR_INTENT:
            if intent.probability >= DECLINE_AT:
                return Route("line", reason, line=LINE_FOR_INTENT[intent.choice])
            return Route("fallback", reason + "; unsure there's nothing to answer")
        if intent.probability < ACT_AT:
            return Route("fallback", reason + "; intent unclear")
        if intent.choice == "referral_how":
            return Route(
                "answer", reason, tool="check_referrals", args={"friend": "all", "about": "how_it_works"}
            )
        if intent.choice == "referral_status":  # about friends, not a store
            words = latest.lower().split()
            friend = next(
                (f.name for f in user.friends if any(w.startswith(f.name.lower()) for w in words)), "all"
            )
            return Route("answer", reason, tool="check_referrals", args={"friend": friend, "about": "status"})
        if store.probability < ACT_AT:
            return Route("fallback", reason + "; store unclear")
        if store.choice == OTHER_STORE:
            return Route("line", reason, line="other_store")
        brand = store.choice
        messages = [latest, *reversed(earlier)]  # newest first: the latest mention wins
        about_it = messages if brand == NO_STORE else _about(brand, latest, earlier)
        named = next((d for m in about_it if (d := read_order_date(m, today))), None)
        about_claim = intent.choice in ("missing_cashback", "file_claim")
        if named == UNCLEAR and about_claim:
            return Route("fallback", reason + "; order date unclear")
        ordered_on = None if named == UNCLEAR else named
        if brand == NO_STORE:
            # "Mera cashback kahan hai?" is clear enough when an order is saved.
            saved = user.order_for(None, ordered_on) if about_claim else None
            if saved is None or saved.tracked:
                return Route("line", reason, line="ask_store")
            brand = saved.brand

        tool = TOOL_FOR_INTENT[intent.choice]
        args: dict[str, Any] = {"brand": brand}

        if about_claim:
            if ordered_on is None and user.order_for(brand) is None:
                return Route("line", reason + "; no clear order date", line="ask_date")
            said = tracked.choice if tracked.probability >= TRACKED_AT else "not_said"
            args["ordered_on"] = ordered_on.isoformat() if ordered_on else "saved"
            if intent.choice == "missing_cashback":
                args["tracked"] = "no" if says_not_tracked(latest) else said
        elif intent.choice in ("payment_options", "which_card"):
            # A message that is only a number is the answer to "how much is the order?".
            amount = next((a for m in messages if (a := read_amount(m, bare_number=True))), None)
            if amount is None:
                return Route("line", reason + "; no clear amount", line="ask_amount")
            if amount == UNCLEAR:
                return Route("fallback", reason + "; amount unclear")
            if intent.choice == "which_card":
                return Route("answer", reason, tool=tool, args=args | {"gift_card_rupees": amount})
            buying = item.choice if item.probability >= ACT_AT else NOT_SAID
            if buying == NOT_SAID and depends_on_item(brand):
                return Route("line", reason + "; no clear item", line="ask_item")
            args |= {"order_amount_rupees": amount, "item": buying}

        return Route("answer", reason, tool=tool, args=args)


def _about(brand: str, latest: str, earlier: Sequence[str]) -> list[str]:
    """Newest first, back to where the user was talking about another store: that date isn't for this one."""
    messages = [latest]
    for message in reversed(earlier):
        named = _stores_in(message)
        if named and brand not in named:
            break
        messages.append(message)
    return messages


def _stores_in(text: str) -> set[str]:
    text, found = text.lower(), set()
    for brand in sorted(STORES, key=lambda b: -len(store_name(b))):  # "Nykaa Fashion" isn't also "Nykaa"
        name = store_name(brand).lower()
        if name in text:
            found.add(brand)
            text = text.replace(name, " ")
    return found
