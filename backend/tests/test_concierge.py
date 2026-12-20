"""The concierge loop, driven by a scripted fake Claude. No network, no cost."""

import time
from datetime import date
from threading import Event
from types import SimpleNamespace
from typing import Any, cast

import anthropic
import pytest
from anthropic.types import MessageParam

from app.account.store import Snapshot
from app.concierge.agent import (
    LIMIT_REPLY,
    MODEL,
    REFUSAL_REPLY,
    Concierge,
)
from app.concierge.lines import LINES
from app.concierge.router import Route
from app.engine.rules import Registry
from app.engine.seed import SEED_RULES

TODAY = date(2026, 12, 22)
CLAIM_ARGS = {"brand": "flipkart", "ordered_on": "2026-12-19", "tracked": "no"}


def text(t: str) -> SimpleNamespace:
    return SimpleNamespace(type="text", text=t)


def tool_use(name: str, args: object, id: str = "tu_1") -> SimpleNamespace:
    return SimpleNamespace(type="tool_use", id=id, name=name, input=args)


def response(stop_reason: str, *blocks: SimpleNamespace) -> SimpleNamespace:
    return SimpleNamespace(stop_reason=stop_reason, content=list(blocks), model=MODEL)


class FakeClaude:
    """Returns scripted responses in order and records every request."""

    def __init__(self, *responses: SimpleNamespace) -> None:
        self._responses = list(responses)
        self.requests: list[dict[str, Any]] = []
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **kwargs: Any) -> SimpleNamespace:
        self.requests.append({**kwargs, "messages": list(kwargs["messages"])})
        return self._responses.pop(0)


def concierge(fake: FakeClaude) -> Concierge:
    return Concierge(cast(anthropic.Anthropic, fake), Registry(SEED_RULES), today=lambda: TODAY)


def test_answers_with_engine_facts_after_a_tool_call() -> None:
    fake = FakeClaude(
        response("tool_use", text("Checking."), tool_use("check_missing_cashback", CLAIM_ARGS)),
        response("end_turn", text("Abhi wait karo. Last day to claim is 9 Jan 2027, 18 days left (R-201).")),
    )
    history: list[MessageParam] = []
    out = concierge(fake).reply(history, "Myntra cashback nahi aaya, order 19 Dec ka tha")

    assert out.verified is True
    assert out.text.startswith("Abhi wait karo")
    assert [c.name for c in out.tool_calls] == ["check_missing_cashback"]
    assert [m["role"] for m in history] == ["user", "assistant", "user", "assistant"]
    tool_result = cast(list[dict[str, Any]], history[2]["content"])[0]
    assert tool_result["tool_use_id"] == "tu_1"
    assert tool_result["is_error"] is False
    assert "9 Jan" in tool_result["content"]
    first_user = cast(list[dict[str, Any]], history[0]["content"])[0]["text"]
    assert first_user.startswith("Today's date (India): 2026-12-22")


def test_request_settings() -> None:
    fake = FakeClaude(response("end_turn", text("Kaunsa store?")))
    concierge(fake).reply([], "cashback nahi aaya")
    req = fake.requests[0]
    assert req["model"] == "claude-haiku-5-5"
    assert "fallbacks" not in req and "betas" not in req  # Haiku has no server-side refusal fallback
    assert req["output_config"] == {"effort": "low"}
    assert "tool_choice" not in req  # forced tool choice is rejected on this model
    assert req["thinking"] == {"type": "adaptive"}  # Claude picks the tools here
    assert "temperature" not in req  # rejected on this model
    assert (
        "2026" not in req["system"][0]["text"]
    )  # today's date goes in the user turn, keeping the system prompt cacheable


def test_a_made_up_number_is_sent_back_for_one_rewrite() -> None:
    fake = FakeClaude(
        response("tool_use", tool_use("check_missing_cashback", CLAIM_ARGS)),
        response("end_turn", text("Claim by 10 Jan 2027.")),  # wrong: the engine said 9 Jan
        response("end_turn", text("Claim by 9 Jan.")),
    )
    history: list[MessageParam] = []
    out = concierge(fake).reply(history, "myntra order 19 Dec, cashback missing")

    assert out.verified is True
    assert out.text == "Claim by 9 Jan."
    assert out.rewrites == 1
    rewrite_request = cast(list[dict[str, Any]], history[4]["content"])[0]["text"]
    assert rewrite_request.startswith("[Automatic check")
    assert "10" in rewrite_request


def test_numbers_from_the_rewrite_request_do_not_become_allowed() -> None:
    fake = FakeClaude(
        response("end_turn", text("You have 10 days.")),
        response("end_turn", text("You still have 10 days.")),
    )
    out = concierge(fake).reply([], "how long do I have?")
    assert out.verified is False
    assert out.text == LINES["check_failed"]["en"]


def test_a_failed_tool_result_is_not_a_number_source() -> None:
    fake = FakeClaude(
        response(
            "tool_use", tool_use("compare_payment_options", {"brand": "myntra", "order_amount_rupees": "x"})
        ),
        response("end_turn", text("Hmm.")),
    )
    history: list[MessageParam] = []
    out = concierge(fake).reply(history, "how to pay?")
    tool_result = cast(list[dict[str, Any]], history[2]["content"])[0]
    assert tool_result["is_error"] is True
    assert out.tool_calls[0].is_error is True


def test_parallel_tool_calls_go_back_in_one_message() -> None:
    fake = FakeClaude(
        response(
            "tool_use",
            tool_use("get_store_rules", {"brand": "myntra"}, id="a"),
            tool_use("check_missing_cashback", CLAIM_ARGS, id="b"),
        ),
        response("end_turn", text("Done.")),
    )
    history: list[MessageParam] = []
    concierge(fake).reply(history, "rules and my claim please")
    results = cast(list[dict[str, Any]], history[2]["content"])
    assert [r["tool_use_id"] for r in results] == ["a", "b"]


def test_refusal_and_limits_get_safe_replies() -> None:
    assert concierge(FakeClaude(response("refusal"))).reply([], "x").text == REFUSAL_REPLY
    assert concierge(FakeClaude(response("max_tokens", text("..")))).reply([], "x").text == LIMIT_REPLY
    looping = FakeClaude(*[response("tool_use", tool_use("get_store_rules", {"brand": "myntra"}))] * 10)
    assert concierge(looping).reply([], "x").text == LIMIT_REPLY


def test_history_is_append_only_across_turns() -> None:
    fake = FakeClaude(response("end_turn", text("Kaunsa store?")), response("end_turn", text("Theek hai.")))
    c = concierge(fake)
    history: list[MessageParam] = []
    c.reply(history, "cashback nahi aaya")
    first_turn = list(history)
    c.reply(history, "myntra")
    assert history[: len(first_turn)] == first_turn
    assert fake.requests[1]["messages"][: len(first_turn)] == first_turn


# --- with Jev routing -------------------------------------------------------------------------------


class FakeRouter:
    def __init__(self, route: Route) -> None:
        self._route = route
        self.calls: list[tuple[str, list[str]]] = []

    def route(self, latest: str, earlier: list[str], today: date, user: Snapshot) -> Route:
        self.calls.append((latest, list(earlier)))
        return self._route


def routed(fake: FakeClaude, route: Route) -> tuple[Concierge, FakeRouter]:
    r = FakeRouter(route)
    c = Concierge(
        cast(anthropic.Anthropic, fake), Registry(SEED_RULES), today=lambda: TODAY, router=cast(Any, r)
    )
    return c, r


def test_a_confident_route_answers_with_one_claude_call() -> None:
    fake = FakeClaude(response("end_turn", text("Abhi wait karo; last day to claim is 9 Jan (R-201).")))
    c, _ = routed(fake, Route("answer", "test", tool="check_missing_cashback", args=CLAIM_ARGS))
    history: list[MessageParam] = []
    out = c.reply(history, "Myntra cashback nahi aaya, order 19 Dec ka tha")

    assert len(fake.requests) == 1  # no tool round trip
    assert fake.requests[0]["thinking"] == {"type": "disabled"}  # only wording the engine's facts
    assert out.verified is True
    assert out.route.startswith("jev:answer")
    assert [t.name for t in out.tool_calls] == ["check_missing_cashback"]
    blocks = cast(list[dict[str, Any]], history[0]["content"])
    assert blocks[1]["text"].startswith(
        "[Engine facts, looked up for this message by check_missing_cashback]"
    )
    assert "9 Jan" in blocks[1]["text"]


def test_engine_facts_from_a_route_are_still_checked() -> None:
    fake = FakeClaude(
        response("end_turn", text("Claim by 10 Jan 2027.")),  # wrong date despite the facts
        response("end_turn", text("Claim by 9 Jan.")),
    )
    c, _ = routed(fake, Route("answer", "test", tool="check_missing_cashback", args=CLAIM_ARGS))
    out = c.reply([], "order 19 Dec")
    assert out.rewrites == 1 and out.verified is True and out.text == "Claim by 9 Jan."


def test_off_topic_gets_a_fixed_reply_and_no_claude_call() -> None:
    fake = FakeClaude()
    c, _ = routed(fake, Route("line", "test", line="off_topic"))
    history: list[MessageParam] = []
    out = c.reply(history, "what's the weather?")
    assert fake.requests == []
    assert out.text == LINES["off_topic"]["en"] and out.verified is True
    assert [m["role"] for m in history] == ["user", "assistant"]


def test_a_greeting_gets_a_fixed_hinglish_hello_and_no_claude_call() -> None:
    fake = FakeClaude()
    c, _ = routed(fake, Route("line", "test", line="greeting"))
    out = c.reply([], "hi bhai")
    assert fake.requests == []
    assert out.text == LINES["greeting"]["hinglish"] and out.verified is True


def test_fallback_runs_the_normal_tool_loop() -> None:
    fake = FakeClaude(response("end_turn", text("Kaunsa store?")))
    c, _ = routed(fake, Route("fallback", "store unclear"))
    history: list[MessageParam] = []
    out = c.reply(history, "cashback nahi aaya")
    assert out.text == "Kaunsa store?"
    assert len(cast(list[Any], history[0]["content"])) == 1  # no engine facts added
    assert out.route.startswith("jev:fallback")


def test_a_failing_routed_tool_adds_no_facts() -> None:
    fake = FakeClaude(response("end_turn", text("Kaunsi date ko order kiya tha?")))
    bad_args = {"brand": "flipkart", "ordered_on": "2027-01-01", "tracked": "no"}  # after "today"
    c, _ = routed(fake, Route("answer", "test", tool="check_missing_cashback", args=bad_args))
    history: list[MessageParam] = []
    out = c.reply(history, "order")
    assert out.tool_calls[0].is_error is True
    assert len(cast(list[Any], history[0]["content"])) == 1


def test_the_router_sees_only_what_the_user_typed_before() -> None:
    fake = FakeClaude(response("end_turn", text("Kaunsa store?")), response("end_turn", text("Ok.")))
    c, r = routed(fake, Route("fallback", "test"))
    history: list[MessageParam] = []
    c.reply(history, "order 19 Dec ka tha")
    c.reply(history, "myntra")
    assert r.calls == [("order 19 Dec ka tha", []), ("myntra", ["order 19 Dec ka tha"])]


def test_asks_for_a_missing_date_once_then_lets_claude_try() -> None:
    fake = FakeClaude(response("end_turn", text("Order ki date bata do?")))
    c, _ = routed(fake, Route("line", "test", line="ask_date"))
    history: list[MessageParam] = []
    first = c.reply(history, "myntra cashback nahi aaya")
    assert first.text == LINES["ask_date"]["hinglish"] and fake.requests == []
    second = c.reply(history, "pichle hafte")
    assert second.text == "Order ki date bata do?" and len(fake.requests) == 1


def test_on_thinking_fires_only_when_claude_is_needed() -> None:
    calls: list[int] = []
    c, _ = routed(FakeClaude(), Route("line", "test", line="greeting"))
    c.reply([], "hi", on_thinking=lambda: calls.append(1))
    assert calls == []
    c, _ = routed(FakeClaude(response("end_turn", text("Ok."))), Route("fallback", "test"))
    c.reply([], "hmm", on_thinking=lambda: calls.append(1))
    assert calls == [1]


def test_tool_calls_carry_the_engine_facts_for_the_screen() -> None:
    fake = FakeClaude(response("end_turn", text("Wait karo.")))
    c, _ = routed(fake, Route("answer", "test", tool="check_missing_cashback", args=CLAIM_ARGS))
    facts = c.reply([], "order 19 Dec").tool_calls[0].facts
    assert facts is not None and facts["last_day_to_claim"] == "9 Jan"


def test_a_reply_in_another_script_is_sent_back() -> None:
    fake = FakeClaude(
        response("end_turn", text("لطفاً تاریخ سفارش را بفرستید")), response("end_turn", text("Date bata do?"))
    )
    out = concierge(fake).reply([], "میندرا cashback")
    assert out.rewrites == 1 and out.text == "Date bata do?"


def test_code_not_claude_picks_the_reply_language() -> None:
    for said, language in [
        ("my cashback is late", "English"),
        ("दस December को", "Hinglish in Latin letters"),
    ]:
        fake = FakeClaude(response("end_turn", text("Ok.")))
        concierge(fake).reply([], said)
        sent = cast(list[dict[str, Any]], fake.requests[0]["messages"][0]["content"])[0]["text"]
        assert f"Reply in: {language}\n\n{said}" in sent


@pytest.mark.parametrize(
    ("said", "expected"),
    [
        ("Use the link.", "Use the link. This is sample data."),
        ("Use the link. Sample data.", "Use the link. Sample data."),
    ],
)
def test_a_payment_answer_always_says_it_is_sample_data(said: str, expected: str) -> None:
    args = {"brand": "myntra", "order_amount_rupees": "4000", "item": "fashion"}
    fake = FakeClaude(
        response("tool_use", tool_use("compare_payment_options", args)), response("end_turn", text(said))
    )
    assert concierge(fake).reply([], "what is the best way to pay").text == expected


def test_a_slow_answer_is_asked_for_twice_and_the_first_to_come_wins() -> None:
    release = Event()
    calls: list[int] = []

    def create(**_: Any) -> SimpleNamespace:
        calls.append(1)
        if len(calls) == 1:
            release.wait(5)
            return response("end_turn", text("late"))
        return response("end_turn", text("quick"))

    client = cast(anthropic.Anthropic, SimpleNamespace(messages=SimpleNamespace(create=create)))
    c = Concierge(client, Registry(SEED_RULES), today=lambda: TODAY, slow_after=0.02)
    out = c.reply([], "hello")
    release.set()
    assert out.text == "quick" and len(calls) == 2


def test_if_one_of_two_tries_fails_the_other_still_answers() -> None:
    calls: list[int] = []

    def create(**_: Any) -> SimpleNamespace:
        calls.append(1)
        if len(calls) == 2:
            raise RuntimeError("second try failed")
        time.sleep(0.1)
        return response("end_turn", text("fine"))

    client = cast(anthropic.Anthropic, SimpleNamespace(messages=SimpleNamespace(create=create)))
    c = Concierge(client, Registry(SEED_RULES), today=lambda: TODAY, slow_after=0.02)
    assert c.reply([], "hello").text == "fine"


def test_claudes_notes_to_itself_never_reach_the_user() -> None:
    fake = FakeClaude(
        response("end_turn", text("Hinglish reply, under 30 words, no markdown.\n\nOrder kab kiya tha?")),
        response("end_turn", text("Order kab kiya tha?")),
    )
    out = concierge(fake).reply([], "cashback nahi aaya")
    assert out.text == "Order kab kiya tha?" and out.rewrites == 1


def test_wording_the_engines_answer_is_a_small_call_that_knows_the_last_exchange() -> None:
    fake = FakeClaude(response("end_turn", text("Wait karo.")), response("end_turn", text("9 Jan tak.")))
    c, _ = routed(fake, Route("answer", "test", tool="check_missing_cashback", args=CLAIM_ARGS))
    history: list[MessageParam] = []
    c.reply(history, "cashback nahi aaya")
    c.reply(history, "itna kyun?")
    first, second = fake.requests
    assert "tools" not in first and len(first["messages"]) == 1
    assert "Before this" not in first["messages"][0]["content"]
    sent = second["messages"][0]["content"]
    assert "the user said: cashback nahi aaya\nand you replied: Wait karo." in sent
    assert "User's message: itna kyun?" in sent and '"say"' in sent


def test_a_rejected_try_is_not_kept_in_the_conversation() -> None:
    fake = FakeClaude(response("end_turn", text("10 Jan.")), response("end_turn", text("11 Jan.")))
    c, _ = routed(fake, Route("answer", "test", tool="check_missing_cashback", args=CLAIM_ARGS))
    history: list[MessageParam] = []
    out = c.reply(history, "cashback nahi aaya")
    assert out.verified is False and out.text == LINES["check_failed"]["hinglish"]
    assert out.tool_calls[0].facts is not None  # the card still shows the engine's answer
    assert [m["role"] for m in history] == ["user", "assistant"] and "Jan." not in str(history[1])


def test_a_reply_in_the_other_language_is_sent_back() -> None:
    fake = FakeClaude(
        response("end_turn", text("Abhi wait karo, 9 Jan tak (R-201).")),
        response("end_turn", text("Wait until 9 Jan for now (R-201).")),
    )
    c, _ = routed(fake, Route("answer", "", tool="check_missing_cashback", args=CLAIM_ARGS))
    out = c.reply([], "what about my Flipkart order from 19 Dec?")
    assert out.text.startswith("Wait until") and out.rewrites == 1
