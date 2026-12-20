"""Max files a claim only after reading it back and hearing a plain yes."""

from datetime import date, timedelta
from typing import Any

import pytest
from anthropic.types import MessageParam

from app.account.api import file_claim
from app.account.store import Account, AccountError
from app.concierge.agent import Concierge, ConciergeReply
from app.concierge.consent import read_answer
from app.concierge.lines import LINES
from app.concierge.router import Route
from app.engine.rules import Registry
from app.engine.seed import SEED_RULES

from .test_concierge import FakeClaude, response, text, tool_use

START = date(2026, 12, 20)


@pytest.mark.parametrize(
    "message",
    "yes|Yes please.|haan|haan, file kar do|ha file karo|हां file कर दो|हां|ok file it|go ahead|yeah, do it"
    "|ஆமா|ஆமா ஃபைல் பண்ணுங்க"
    "|అవును ఫైల్ చేయండి|হ্যাঁ ফাইল করে দিন|हो|हो file करा".split("|"),
)
def test_a_plain_yes(message: str) -> None:
    assert read_answer(message) == "yes"


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("no", "no"),
        ("nahi", "no"),
        ("haan ruko abhi mat karo", "no"),
        ("வேண்டாம்", "no"),
        ("వద్దు", "no"),
        ("না", "no"),
        ("नको", "no"),
        ("haan but amount galat hai", "unclear"),
        ("yes?", "unclear"),
        ("kal kar dena", "unclear"),
        ("hmm", "unclear"),
        ("what is the last date?", "unclear"),
        ("file", "unclear"),
    ],
)
def test_anything_else_is_not_a_yes(message: str, expected: str) -> None:
    assert read_answer(message) == expected


class Routes:
    """Stands in for Jev: always the same route."""

    def __init__(self, route: Route) -> None:
        self._route = route

    def route(self, *_: Any) -> Route:
        return self._route


class Chat:
    """One conversation about a Flipkart order whose claim can go in."""

    def __init__(self, route: Route, *claude: Any, days: int = 18) -> None:
        self.account = Account(lambda: START)
        self.order = self.account.add_sample_order()
        self.account.move_to(START + timedelta(days))
        self.route = route
        self.claude = FakeClaude(*claude)
        self.history: list[MessageParam] = []
        self.last: ConciergeReply | None = None

    def file(self, order_id: str) -> bool:
        try:
            file_claim(self.account, order_id)
        except AccountError:
            return False
        return True

    def say(self, message: str) -> ConciergeReply:
        max_ = Concierge(
            self.claude,  # type: ignore[arg-type]
            Registry(SEED_RULES),
            today=self.account.today,
            router=Routes(self.route),  # type: ignore[arg-type]
            user=self.account.snapshot,
            file_claim=self.file,
        )
        self.last = max_.reply(self.history, message, offer=self.last.offer if self.last else None)
        return self.last

    @property
    def filed(self) -> bool:
        return self.account.order(self.order.id).claimed_on is not None


FILE_IT = Route("answer", "", tool="file_claim", args={"brand": "flipkart", "ordered_on": "saved"})
THANKS = Route("line", "", line="thanks")


def test_file_it_then_yes() -> None:
    chat = Chat(FILE_IT)
    asked = chat.say("mere liye file kar do")
    assert "₹3,998" in asked.text and "20 Dec" in asked.text and asked.text.endswith("?")
    assert not chat.filed
    done = chat.say("haan")
    assert done.text == LINES["filed"]["hinglish"].format(store="Flipkart")
    assert chat.filed
    assert done.tool_calls[-1].facts and done.tool_calls[-1].facts["status"] == "claimed"
    assert chat.claude.requests == []  # no model took part


def test_it_reads_back_and_files_in_the_language_of_the_chat() -> None:
    chat = Chat(FILE_IT)
    assert chat.say("எனக்காக claim file பண்ணுங்க").text.endswith("file பண்ணட்டுமா?")
    assert "My Claims-ல" in chat.say("ஆமா").text
    assert chat.filed


def test_no_files_nothing_and_a_later_yes_has_nothing_to_agree_to() -> None:
    chat = Chat(FILE_IT)
    chat.say("file it for me")
    assert chat.say("no").text == LINES["not_filed"]["en"]
    chat.route = THANKS
    chat.say("yes")
    assert not chat.filed


def test_an_unclear_answer_is_asked_again() -> None:
    chat = Chat(FILE_IT)
    chat.say("file it for me")
    chat.route = THANKS
    assert chat.say("hmm").text == LINES["yes_or_no"]["en"]
    assert not chat.filed
    chat.say("yes")
    assert chat.filed


def test_a_question_in_between_is_answered_and_drops_the_read_back() -> None:
    chat = Chat(FILE_IT, response("end_turn", text("The last day to claim is 9 Jan (R-201).")))
    chat.say("file it for me")
    chat.route = Route(
        "answer",
        "",
        tool="check_missing_cashback",
        args={"brand": "flipkart", "ordered_on": "saved", "tracked": "no"},
    )
    assert "9 Jan" in chat.say("when is the last day?").text
    assert not chat.filed
    assert chat.say("yes").text.endswith("?")  # yes to "shall I file it?": read back first
    assert not chat.filed
    chat.say("yes")
    assert chat.filed


def test_a_claim_that_cannot_go_in_yet_is_not_offered() -> None:
    chat = Chat(FILE_IT, response("end_turn", text("Wait. It isn't time to file yet.")), days=1)
    reply = chat.say("file it for me")
    assert reply.offer is None
    chat.route = THANKS
    chat.say("yes")
    assert not chat.filed


def test_an_order_deleted_after_the_read_back_is_not_filed() -> None:
    chat = Chat(FILE_IT)
    chat.say("file it for me")
    chat.account.delete_order(chat.order.id)
    assert chat.say("yes").text == LINES["cannot_file"]["en"]


def test_claude_can_start_it_but_never_files() -> None:
    call = tool_use("file_claim", {"brand": "flipkart", "ordered_on": "saved"})
    chat = Chat(Route("fallback", "jev unavailable"), response("tool_use", call))
    reply = chat.say("please file that claim for me")
    assert reply.text.startswith("That's your Flipkart order")
    assert not chat.filed
    assert [m["role"] for m in chat.history] == ["user", "assistant", "user", "assistant"]
    chat.say("yes")
    assert chat.filed
