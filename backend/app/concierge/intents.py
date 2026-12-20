"""The choices Jev picks from, and what each intent leads to."""

from typing import Any

from .lines import LineName
from .sample_routes import ITEMS

# Similar options say what they are not for, with examples: TypeSafe's advice for options that get confused.
INTENTS: dict[str, Any] = {
    "missing_cashback": {
        "what": "The user's cashback on an order: not received, late, shown or not shown as tracked in the "
        "app, or when and how to claim it. Describing the problem is enough; it need not be a question. In "
        "this app an order that isn't tracked means its cashback isn't tracked",
        "not_for": "App login or account problems; choosing how to pay for a new order; where a parcel is",
        "examples": [
            "Myntra ka cashback nahi aaya",
            "my Croma order from 5 Nov isn't tracked",
            "app mein tracked nahi dikha raha",
            "order 5 Nov ka tha, tracked dikha raha hai, paisa kab aayega?",
            "when is the last day to claim?",
        ],
    },
    "file_claim": {
        "what": "Asks Max to file, submit or send the missing-cashback claim for them",
        "not_for": "Asking whether, when or how to claim, or only saying that cashback is missing",
        "examples": ["mere liye file kar do", "file it for me", "claim bhej do", "can you submit the claim?"],
    },
    "payment_options": {
        "what": "How to shop for an order to save the most: by gift card or through the cashback link",
        "not_for": "Cashback on an order already placed; which bank card or credit card to pay with",
        "examples": [
            "gift card loon ya cashback link?",
            "best way to pay for a 3000 rupee order",
            "makeup / kapde / phone (after asking how to pay)",
        ],
    },
    "which_card": {
        "what": "Which of their bank or credit cards to pay with, usually to buy a gift card or voucher",
        "not_for": "Choosing between a gift card and the cashback link",
        "examples": [
            "Flipkart ka 20000 ka gift card, kaunsa card use karu?",
            "which credit card is best for this voucher?",
        ],
    },
    "store_rules": {
        "what": "What a store's cashback rules or terms are, or where a rule comes from",
        "not_for": "What the user should do about one particular order",
        "examples": ["Myntra ke cashback rules kya hain?", "where does that rule come from?"],
    },
    "referral_how": {
        "what": "How inviting friends to the app works in general, or what each person would get for it",
        "not_for": "A friend who has already joined, or a reward the user is waiting for",
        "examples": ["refer karne pe kya milega?", "how does refer and earn work?", "dost ko kya milega?"],
    },
    "referral_status": {
        "what": "The user's own referrals: a friend who joined, or a referral reward earned or awaited",
        "not_for": "Cashback on the user's own order; how the referral programme works in general",
        "examples": [
            "mera referral reward kab aayega?",
            "Rohan joined with my link, where's my reward?",
            "aur Dev ka kya hua? (after asking about referrals)",
        ],
    },
    "greeting": {
        "what": "Only a hello, with no question or request in it",
        "examples": ["hi", "namaste bhai"],
    },
    "thanks": {
        "what": "Only a thank-you, an okay or a goodbye, with nothing new asked",
        "examples": ["ok thanks", "theek hai, samajh gaya", "bye"],
    },
    "other": {
        "what": "Not about cashback, ways to pay or store rules",
        "not_for": "Anything about cashback, or an order that isn't tracked, even when it mentions the app",
        "examples": ["app login nahi ho raha", "parcel kab deliver hoga?", "aaj mausam kaisa hai?"],
    },
}
TRACKED: dict[str, Any] = {
    "yes": {
        "what": "The user says the app shows the order or its cashback as tracked or pending, or asks what "
        "happens if it does",
        "examples": ["tracked dikha raha hai", "it says pending", "agar app mein tracked dikha raha ho to?"],
    },
    "no": {
        "what": "The user says the app does not show the order or its cashback as tracked",
        "examples": [
            "app mein tracked nahi dikha raha",
            "ऐप में tracked नहीं है",
            "my order isn't showing as tracked",
            "app-ல tracked-னு காட்டல",
            "ట్రాక్ కాలేదు",
            "app-এ tracked হয়নি",
            "app मध्ये tracked दिसत नाही",
        ],
    },
    "not_said": {
        "what": "The user doesn't mention tracking. Only says the cashback or money hasn't come, or nothing",
        "not_for": "Messages that say the app does or doesn't show it as tracked",
        "examples": ["cashback nahi aaya", "paisa kab milega?"],
    },
}
NOT_SAID = "not_said"
ITEM_OPTIONS = {**ITEMS, NOT_SAID: "The messages don't say what is being bought"}
NO_STORE = "no_store"
OTHER_STORE = "other_store"

LINE_FOR_INTENT: dict[str, LineName] = {"greeting": "greeting", "thanks": "thanks", "other": "off_topic"}
TOOL_FOR_INTENT = {
    "missing_cashback": "check_missing_cashback",
    "file_claim": "file_claim",
    "payment_options": "compare_payment_options",
    "which_card": "choose_card",
    "store_rules": "get_store_rules",
    "referral_how": "check_referrals",
    "referral_status": "check_referrals",
}
