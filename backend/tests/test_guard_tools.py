import json
from datetime import date
from typing import Any

from app.concierge.guard import dates_in, numbers_in, unverified_numbers
from app.concierge.tools import TOOLS, run_tool
from app.engine.rules import Registry
from app.engine.seed import SEED_RULES

registry = Registry(SEED_RULES)
TODAY = date(2026, 12, 22)

# --- guard ------------------------------------------------------------------------------------------


def test_numbers_are_normalised() -> None:
    assert numbers_in("₹4,000 and ₹1,50,000, R-087, ₹12.50 by 9 Jan 2027.") == [
        "4000",
        "150000",
        "87",
        "12.5",
        "9",
        "2027",
    ]


def test_reply_numbers_must_come_from_sources() -> None:
    source = '{"last_day_to_claim": "9 Jan 2027", "days_left_to_claim": 18}'
    assert unverified_numbers("File by 9 Jan 2027, 18 days left.", [source]) == []
    assert unverified_numbers("File by 10 Jan 2027, 18 days left.", [source]) == ["10", "10 Jan"]
    assert unverified_numbers("₹4,000 order", ["I paid 4000"]) == []  # the user's own words count


def test_dates_must_match_as_a_whole() -> None:
    # The rule says "before the 10th", so the number 10 is known, but 10 Jan is not a date the engine gave.
    sources = [
        "Raise a missing cashback request before the 10th of the following month.",
        '{"last_day_to_claim": "9 Jan 2027"}',
    ]
    assert unverified_numbers("Claim by 10 Jan 2027.", sources) == ["10 Jan"]
    assert unverified_numbers("Claim by January 10th.", sources) == ["10 Jan"]
    assert unverified_numbers("Claim by 2027-01-10.", sources) == ["1", "10 Jan"]
    assert unverified_numbers("Claim by 9 Jan, before the 10th.", sources) == []
    assert unverified_numbers("Claim by January 9th, 2027.", sources) == []
    assert unverified_numbers("Claim by 9th of Jan.", sources) == []


def test_dates_are_read_in_common_forms() -> None:
    assert dates_in("9 Jan, 18th January, Jan 9, December 19th, 2027-01-09, 9 januari") == [
        "9 Jan",
        "18 Jan",
        "9 Jan",
        "19 Dec",
        "9 Jan",
        "9 Jan",
    ]


def test_digits_inside_links_count_for_nothing() -> None:
    source = '{"url": "https://www.maximize.money/brands/ca52e965-2d8c-4050"}'
    assert unverified_numbers("You could save ₹965.", [source]) == ["965"]
    assert unverified_numbers("See https://x.test/a/2027/99 for details.", []) == []


def test_text_without_numbers_passes() -> None:
    assert unverified_numbers("Aapka cashback abhi track nahi hua.", []) == []


# --- tools ------------------------------------------------------------------------------------------


def test_every_tool_is_strict_with_a_closed_schema() -> None:
    for tool in TOOLS:
        assert tool.get("strict") is True
        assert tool["input_schema"].get("additionalProperties") is False


def call(name: str, args: object) -> tuple[Any, bool]:
    result = run_tool(registry, TODAY, name, args)
    return (result.text if result.is_error else result.facts), result.is_error


def test_check_missing_cashback_returns_ready_to_say_facts() -> None:
    facts, is_error = call(
        "check_missing_cashback", {"brand": "Flipkart", "ordered_on": "2026-12-19", "tracked": "no"}
    )
    assert not is_error and isinstance(facts, dict)
    assert facts["status"] == "waiting"
    assert facts["last_day_to_claim"] == "9 Jan"
    assert facts["tracking_can_take_until"] == "18 Jan"
    assert facts["days_left_to_claim"] == 18
    assert facts["deadline_before_tracking_ends"] is True
    assert [r["id"] for r in facts["rules"]] == ["R-201", "R-203", "R-205"]
    # Found in the live test: the raw "before the 10th" was retold as "the deadline is the 10th".
    assert facts["rules"][0]["statement"] == "A claim has to be in by 9 Jan"
    assert "10th" not in json.dumps(facts)


def test_compare_payment_options_is_labelled_sample_and_ranked() -> None:
    facts, is_error = call(
        "compare_payment_options", {"brand": "flipkart", "order_amount_rupees": "4,000", "item": "fashion"}
    )
    assert not is_error and isinstance(facts, dict)
    assert facts["data"].startswith("SAMPLE")
    assert facts["order_amount"] == "₹4,000"
    best, second = facts["best_first"]
    assert best["expected_saving"] == "₹159"  # an estimate, so whole rupees
    assert best["chance_it_arrives_percent"] == 59
    assert second["expected_saving"] == "₹78"
    assert second["chance_it_arrives_percent"] is None
    assert [r["id"] for r in second["rules"]] == ["R-202"]


def test_tool_errors_are_returned_not_raised() -> None:
    cases: list[tuple[str, object, str]] = [
        (
            "check_missing_cashback",
            {"brand": "amazon", "ordered_on": "2026-12-19", "tracked": "no"},
            "Missing",
        ),
        (
            "check_missing_cashback",
            {"brand": "flipkart", "ordered_on": "2026-02-30", "tracked": "no"},
            "Invalid",
        ),
        (
            "check_missing_cashback",
            {"brand": "flipkart", "ordered_on": "2027-01-01", "tracked": "no"},
            "before",
        ),
        ("check_missing_cashback", {"brand": "myntra"}, "Invalid"),
        ("compare_payment_options", {"brand": "myntra", "order_amount_rupees": "abc"}, "Not a valid"),
        ("compare_payment_options", {"brand": "myntra", "order_amount_rupees": "0"}, "more than zero"),
        ("compare_payment_options", {"brand": "myntra", "order_amount_rupees": "19.999"}, "Not a valid"),
        ("compare_payment_options", {"brand": "amazon", "order_amount_rupees": "100"}, "No payment options"),
        ("get_store_rules", {"brand": "amazon"}, "No rules"),
        ("get_store_rules", {"brand": "myntra", "extra": 1}, "Invalid"),
        ("delete_everything", {}, "Unknown tool"),
        ("get_store_rules", "myntra", "must be an object"),
    ]
    for name, args, expected in cases:
        text, is_error = call(name, args)
        assert is_error, (name, args)
        assert expected in str(text), (name, args, text)


def test_get_store_rules_lists_sources() -> None:
    facts, is_error = call("get_store_rules", {"brand": "myntra"})
    assert not is_error and isinstance(facts, dict)
    assert [r["id"] for r in facts["rules"]] == ["R-115", "R-114", "R-088", "R-089"]


def test_claim_check_says_so_when_tracking_was_not_mentioned() -> None:
    base = {"brand": "flipkart", "ordered_on": "2026-12-19"}
    unsaid, _ = call("check_missing_cashback", {**base, "tracked": "not_said"})
    assert "only if it is NOT tracked" in unsaid["assumption"]
    assert unsaid["if_still_not_tracked_file_from"] == "2 Jan"

    no, _ = call("check_missing_cashback", {**base, "tracked": "no"})
    assert "assumption" not in no

    yes, _ = call("check_missing_cashback", {**base, "tracked": "yes"})
    assert yes["status"] == "tracked"
    assert "last_day_to_claim" not in yes and "if_still_not_tracked_file_from" not in yes  # nothing to claim
    assert [r["id"] for r in yes["rules"]] == ["R-204"]  # only how long validation takes


def test_claude_is_told_what_to_say_apart_from_the_background() -> None:
    def say(name: str, args: dict[str, str]) -> str:
        result = json.loads(run_tool(registry, TODAY, name, args).text)
        assert set(result) == {"say", "only_if_asked"}
        return str(result["say"])

    claim = {"brand": "flipkart", "ordered_on": "2026-12-19"}
    assert say("check_missing_cashback", {**claim, "tracked": "no"}) == (
        "Wait. If it still isn't tracked on 2 Jan, file a claim that day. Last day: 9 Jan. (R-201)"
    )
    unsaid = say("check_missing_cashback", {**claim, "tracked": "not_said"})
    assert unsaid.startswith(
        "If the Maximize app does NOT show it as tracked: "
    )  # the condition must be said
    pay = say(
        "compare_payment_options", {"brand": "myntra", "order_amount_rupees": "4000", "item": "fashion"}
    )
    assert (
        "gift card, certain saving ₹130. Second" in pay
        and "₹80 cashback if it arrives, which is about 59% likely" in pay
        and "Sample" in pay
    )


def test_payment_rules_go_to_the_card_and_not_to_claude() -> None:
    args = {"brand": "myntra", "order_amount_rupees": "4000", "item": "fashion"}
    result = run_tool(registry, TODAY, "compare_payment_options", args)
    assert result.facts is not None and all(o["rules"] for o in result.facts["best_first"])
    assert "rules" not in result.text


def test_stores_that_accept_no_claims_say_so_and_offer_no_claim_message() -> None:
    claim = {"brand": "myntra", "ordered_on": "2026-12-19", "tracked": "no"}
    result = run_tool(registry, TODAY, "check_missing_cashback", claim)
    assert result.facts is not None
    assert result.facts["status"] == "no_claims" and "claim_kit" not in result.facts
    assert "last_day_to_claim" not in result.facts
    assert "Myntra's terms don't accept missing-cashback claims" in json.loads(result.text)["say"]


def test_claim_message_is_offered_only_while_a_claim_is_possible() -> None:
    for ordered_on, offered in (("2026-12-19", True), ("2026-12-01", True), ("2026-11-05", False)):
        args = {"brand": "flipkart", "ordered_on": ordered_on, "tracked": "no"}
        facts = run_tool(registry, TODAY, "check_missing_cashback", args).facts
        assert facts is not None and ("claim_kit" in facts) is offered, ordered_on


def test_reasons_are_for_the_screen_and_every_rule_they_name_is_listed() -> None:
    claim = {"brand": "flipkart", "ordered_on": "2026-12-01", "tracked": "no"}
    result = run_tool(registry, TODAY, "check_missing_cashback", claim)
    assert result.facts is not None and '"why"' not in result.text and "claim_kit" not in result.text
    listed = {r["id"] for r in result.facts["rules"]}
    assert {step["rule"] for step in result.facts["why"]} - {None} == listed


def test_cashback_depends_on_the_item_where_the_store_says_so() -> None:
    def best(brand: str, item: str) -> str:
        args = {"brand": brand, "order_amount_rupees": "4000", "item": item}
        facts = run_tool(registry, TODAY, "compare_payment_options", args).facts
        assert facts is not None
        return str(facts["best_first"][0]["label"])

    assert "Maximize link (6.7%" in best("flipkart", "fashion")
    assert "gift card" in best("flipkart", "phone")
    assert "gift card" in best("ajio", "not_said")  # one rate for everything: no need to ask
    args = {"brand": "myntra", "order_amount_rupees": "4000", "item": "not_said"}
    asked = run_tool(registry, TODAY, "compare_payment_options", args)
    assert asked.is_error and "Ask what they are buying" in asked.text


def test_cashback_stops_at_the_listed_maximum() -> None:
    args = {"brand": "flipkart", "order_amount_rupees": "50000", "item": "electronics"}
    facts = run_tool(registry, TODAY, "compare_payment_options", args).facts
    assert facts is not None
    link = next(o for o in facts["best_first"] if "link" in o["label"])
    assert link["saving_that_may_not_arrive"] == "₹180"


def test_a_rules_answer_names_every_limit_on_claiming() -> None:
    say = json.loads(run_tool(registry, TODAY, "get_store_rules", {"brand": "tata cliq"}).text)["say"]
    assert "before the 10th" in say and "within 30 days" in say
