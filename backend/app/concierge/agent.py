"""The concierge: Jev routes, the engine decides, Claude talks.

1. Jev (optional) reads the message. If it is confident and the values are clear, the engine's answer is
   looked up straight away and Claude only phrases it: one Claude call. Greetings, off-topic messages and
   questions for one missing detail are fixed lines with no Claude call at all.
2. Otherwise Claude runs a manual tool loop (not the SDK's tool runner), which can ask follow-up questions.
3. Either way, every final reply is checked before the user sees it: any number or date that didn't come
   from the engine or the user sends the reply back for one rewrite.

Filing a claim is the one thing Max does rather than says, so no model takes part in it: code reads the
saved order back, code decides whether the answer was a yes, and the account checks the claim again.
"""

import logging
import time
from collections.abc import Callable
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from dataclasses import dataclass, field
from datetime import date
from typing import Any, cast

import anthropic
from anthropic.types import Message, MessageParam

from ..account.store import Snapshot
from ..engine.dates import today_in_india
from ..engine.rules import Registry
from ..engine.seed import store_name
from .consent import read_answer
from .lines import LINES, Language, language_of
from .prompts import (
    DATE_PREFIX,
    FACTS_PREFIX,
    LANGUAGE_NAMES,
    SYSTEM_PROMPT,
    WORDING_PROMPT,
    rewrite_request,
)
from .reply_check import label_samples, problems_in
from .router import JevRouter, Route
from .tools import TOOLS, claim_to_read_back, run_tool
from .transcript import last_exchange, sources_of, user_texts

logger = logging.getLogger("max")
_POOL = ThreadPoolExecutor(max_workers=16, thread_name_prefix="claude")

# Haiku: fast and cheap. The engine does the thinking; the model only picks tools and phrases the answer.
MODEL = "claude-haiku-5-5"
MAX_TOKENS = 4_000  # for thinking and a two-sentence reply
MAX_TOOL_ROUNDS = 3
SHORT_NO = 4  # words; "no, when is the last day to claim?" also needs an answer

REFUSAL_REPLY = "Sorry, I can't help with that one. I can check missing cashback or compare ways to pay."
LIMIT_REPLY = "Sorry, that took too many steps. Could you ask again in one line?"


@dataclass(frozen=True, slots=True)
class ToolCall:
    name: str
    input: object
    is_error: bool
    facts: dict[str, Any] | None = None  # what the engine answered, for the screen


@dataclass(frozen=True, slots=True)
class Offer:
    """A claim Max could file next. Only a yes to the read-back files it."""

    order_id: str
    read_back: bool


@dataclass(slots=True)
class ConciergeReply:
    text: str
    verified: bool  # every number in `text` came from a tool or the user
    model: str | None = None  # the model that answered
    tool_calls: list[ToolCall] = field(default_factory=list)
    rewrites: int = 0
    route: str = "claude"  # how this turn was handled, for the trace
    language: Language = "hinglish"
    offer: Offer | None = None  # to be passed to `reply` with the user's next message


class Concierge:
    def __init__(
        self,
        client: anthropic.Anthropic,
        registry: Registry,
        today: Callable[[], date] = today_in_india,
        router: JevRouter | None = None,
        slow_after: float = 2.5,
        user: Callable[[], Snapshot] = Snapshot,
        file_claim: Callable[[str], bool] = lambda _: False,
    ) -> None:
        self._slow_after = slow_after
        self._client = client
        self._registry = registry
        self._today = today
        self._router = router
        self._user = user  # the orders and card signals Max may use
        self._file_claim = file_claim  # files the claim for an order id; False if it can't be filed

    def prepare(self, history: list[MessageParam], user_text: str) -> Route | None:
        """The routing half of `reply`, done early on a call, before we're sure the user has finished."""
        if self._router is None:
            return None
        return self._router.route(user_text, user_texts(history), self._today(), self._user())

    def reply(
        self,
        history: list[MessageParam],
        user_text: str,
        on_thinking: Callable[[], None] = lambda: None,
        route: Route | None = None,
        offer: Offer | None = None,
        default_language: Language = "hinglish",
    ) -> ConciergeReply:
        """Answer one user message. Appends this turn (append-only) to `history`.

        `on_thinking` is called once if the answer needs Claude, so voice can say something meanwhile.
        `route` is what `prepare` returned for this same message, if it was called.
        `offer` is the one in the last reply; `default_language` is used until a message settles it.
        """
        today, user = self._today(), self._user()
        earlier = user_texts(history)
        language = language_of([user_text, *reversed(earlier)], default_language)
        out = ConciergeReply(text="", verified=False, language=language)
        head = f"{DATE_PREFIX}{today.isoformat()}\nReply in: {LANGUAGE_NAMES[language]}"
        content: list[Any] = [{"type": "text", "text": f"{head}\n\n{user_text}"}]

        if offer is not None and self._answer_offer(history, content, user_text, offer, out):
            return out
        if self._router is not None:
            route = route or self._router.route(user_text, earlier, today, user)
            out.route = f"jev:{route.kind} ({route.reason})"
            if self._follow_route(history, content, user_text, route, offer, out):
                return out

        on_thinking()
        if len(content) > 1:  # the engine already answered; Claude only words it
            return self._word(history, content, user_text, language, out)
        return self._converse(history, content, today, user, out)

    def _follow_route(
        self,
        history: list[MessageParam],
        content: list[Any],
        user_text: str,
        route: Route,
        offer: Offer | None,
        out: ConciergeReply,
    ) -> bool:
        """Do what the router decided. True if that finished the turn without Claude.

        When the engine answers, its facts are added to `content` for Claude to put into words.
        """
        line = LINES[route.line][out.language] if route.line else None
        if offer is not None and offer.read_back and route.line in ("greeting", "thanks", "off_topic"):
            if read_answer(user_text) == "no":
                _say_line(history, content, LINES["not_filed"][out.language], out)
            else:  # something like "hmm": ask once more, plainly
                out.offer = offer
                _say_line(history, content, LINES["yes_or_no"][out.language], out)
            return True
        # Asked the same thing a moment ago? Then we can't read the answer: let Claude sort it out.
        if line is not None and not (route.asks and history and history[-1]["content"] == line):
            _say_line(history, content, line, out)
            return True
        if route.kind != "answer" or route.tool is None:
            return False
        result = run_tool(self._registry, self._today(), route.tool, route.args, self._user())
        out.tool_calls.append(ToolCall(route.tool, route.args, result.is_error, result.facts))
        if result.is_error:  # Claude's tool loop handles it as if there were no route
            return False
        content.append({"type": "text", "text": f"{FACTS_PREFIX} by {route.tool}]\n{result.text}"})
        if route.tool == "file_claim" and self._read_back(out):
            _say_line(history, content, out.text, out)
            return True
        return False

    def _converse(
        self,
        history: list[MessageParam],
        content: list[Any],
        today: date,
        user: Snapshot,
        out: ConciergeReply,
    ) -> ConciergeReply:
        """Let Claude call tools until it has an answer, with one rewrite if the check finds a problem."""
        history.append({"role": "user", "content": content})
        rewrite_asked = False

        for _ in range(MAX_TOOL_ROUNDS + 2):  # +2: the final answer and one rewrite
            response = self._ask(self._conversation_request(history))
            out.model = response.model
            # Append the full content (thinking blocks included) and never edit it later.
            history.append({"role": "assistant", "content": cast(Any, response.content)})

            if response.stop_reason == "tool_use":
                results = self._run_tools(response, today, user, out)
                if out.tool_calls[-1].name == "file_claim" and self._read_back(out):
                    return _say_line(history, results, out.text, out)
                history.append({"role": "user", "content": results})
                continue
            if response.stop_reason == "refusal":
                return _give_up(history, out, REFUSAL_REPLY)
            text = "".join(b.text for b in response.content if b.type == "text").strip()
            if response.stop_reason != "end_turn" or not text:  # max_tokens, or anything unexpected
                return _give_up(history, out, LIMIT_REPLY)

            problems = problems_in(text, sources_of(history), out.language)
            if not problems:
                text = label_samples(text, _worked(out), out.language)
                out.text, out.verified, out.offer = text, True, _offer_in(out)
                return out
            if rewrite_asked:
                out.text = LINES["check_failed"][out.language]
                return out
            rewrite_asked = True
            logger.info("reply sent back for a rewrite: %s", "; ".join(problems))
            out.rewrites += 1
            history.append({"role": "user", "content": [{"type": "text", "text": rewrite_request(problems)}]})

        out.text = LIMIT_REPLY
        return out

    def _answer_offer(
        self,
        history: list[MessageParam],
        content: list[Any],
        user_text: str,
        offer: Offer,
        out: ConciergeReply,
    ) -> bool:
        """Deal with a plain yes or no to a claim Max offered to file. False if it's anything else."""
        answer = read_answer(user_text)
        lines = {name: LINES[name][out.language] for name in ("not_filed", "cannot_file", "filed")}
        if answer == "no" and offer.read_back and len(user_text.split()) <= SHORT_NO:
            _say_line(history, content, lines["not_filed"], out)
        elif answer != "yes":
            return False
        elif not offer.read_back:
            self._look_up_claim(offer, out)
            if not self._read_back(out):
                return False
            _say_line(history, content, out.text, out)
        elif not self._file_claim(offer.order_id):
            _say_line(history, content, lines["cannot_file"], out)
        else:
            store = self._look_up_claim(offer, out)
            _say_line(history, content, lines["filed"].format(store=store), out)
        out.route = f"claim:{answer}"
        return True

    def _look_up_claim(self, offer: Offer, out: ConciergeReply) -> str:
        """Put the order as it is now on the screen. Returns the store's name."""
        user = self._user()
        order = next((o for o in user.orders if o.id == offer.order_id), None)
        if order is None:
            return ""
        args = {"brand": order.brand, "ordered_on": order.ordered_on.isoformat()}
        result = run_tool(self._registry, self._today(), "file_claim", args, user)
        out.tool_calls.append(ToolCall("file_claim", args, result.is_error, result.facts))
        return store_name(order.brand)

    def _read_back(self, out: ConciergeReply) -> bool:
        """Ask the user to confirm the claim just looked up. False if it can't be filed now."""
        call = out.tool_calls[-1] if out.tool_calls else None
        claim = claim_to_read_back(call.name, call.facts) if call else None
        if claim is None:
            return False
        out.text = LINES["ask_to_file"][out.language].format(**claim)
        out.offer = Offer(claim["id"], read_back=True)
        return True

    def _word(
        self,
        history: list[MessageParam],
        content: list[Any],
        user_text: str,
        language: Language,
        out: ConciergeReply,
    ) -> ConciergeReply:
        """Put the engine's answer into words, with one more try if the check finds a problem."""
        facts = str(content[-1]["text"])
        head = f"Reply in: {LANGUAGE_NAMES[language]}\n{last_exchange(history)}"
        # The language again at the end: after a Hinglish answer, an English question got a Hinglish one.
        request = f"{head}User's message: {user_text}\n\n{facts}\n\nWrite it in {LANGUAGE_NAMES[language]}."
        messages: list[MessageParam] = [{"role": "user", "content": request}]
        sources = [*sources_of(history), user_text, facts]
        for attempt in range(2):
            response = self._ask(
                {
                    "max_tokens": 1000,
                    "system": WORDING_PROMPT,
                    "messages": messages,
                    "thinking": {"type": "disabled"},
                }
            )
            out.model = response.model
            text = "".join(b.text for b in response.content if b.type == "text").strip()
            if response.stop_reason != "end_turn" or not text:
                break
            problems = problems_in(text, sources, language)
            if not problems:
                text = label_samples(text, _worked(out), language)
                out.text, out.verified, out.offer = text, True, _offer_in(out)
                break
            if attempt == 0:
                logger.info("reply sent back for a rewrite: %s", "; ".join(problems))
                out.rewrites += 1
                messages = [
                    *messages,
                    {"role": "assistant", "content": text},
                    {"role": "user", "content": rewrite_request(problems)},
                ]
        if not out.verified:
            out.text = LINES["check_failed"][language]
        # The conversation keeps the facts and the final reply, not a rejected try.
        history.append({"role": "user", "content": content})
        history.append({"role": "assistant", "content": out.text})
        return out

    def _conversation_request(self, history: list[MessageParam]) -> dict[str, Any]:
        return {
            "max_tokens": MAX_TOKENS,
            # Cached on its own too, so a new conversation reuses the tools and prompt of the last one.
            "system": [{"type": "text", "text": SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}}],
            "tools": TOOLS,
            "messages": history,
            "thinking": {"type": "adaptive"},
            "cache_control": {"type": "ephemeral"},
        }

    def _ask(self, request: dict[str, Any]) -> Message:
        """Ask Claude; if it is unusually slow, ask once more and take whichever answer comes first.

        Answers normally take about 2 s, but one in a live call took 5 s, which is a long silence.
        """
        started = time.perf_counter()
        first = _POOL.submit(self._create, request)
        done, _ = wait([first], timeout=self._slow_after)
        if done:
            response = first.result()
        else:
            logger.info("claude is slow: asking a second time")
            second = _POOL.submit(self._create, request)
            done, pending = wait([first, second], return_when=FIRST_COMPLETED)
            winner = next((f for f in done if f.exception() is None), None)
            response = (winner or next(iter(pending or done))).result()
        logger.info("claude answered in %.2fs (%s)", time.perf_counter() - started, response.stop_reason)
        return response

    def _create(self, request: dict[str, Any]) -> Message:
        # Low effort: the engine did the thinking; keep replies quick.
        return cast(
            Message, self._client.messages.create(model=MODEL, output_config={"effort": "low"}, **request)
        )

    def _run_tools(self, response: Message, today: date, user: Snapshot, out: ConciergeReply) -> list[Any]:
        """Run every tool call in the response; all results go back in one user message."""
        results = []
        for block in response.content:
            if block.type != "tool_use":
                continue
            result = run_tool(self._registry, today, block.name, block.input, user)
            out.tool_calls.append(ToolCall(block.name, block.input, result.is_error, result.facts))
            results.append(
                {
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": result.text,
                    "is_error": result.is_error,
                }
            )
        return results


def _say_line(
    history: list[MessageParam], content: list[Any], text: str, out: ConciergeReply
) -> ConciergeReply:
    """End the turn with words from code, which need no check."""
    history.append({"role": "user", "content": content})
    history.append({"role": "assistant", "content": text})
    out.text, out.verified = text, True
    return out


def _worked(out: ConciergeReply) -> list[str]:
    """The tools that gave an answer this turn."""
    return [call.name for call in out.tool_calls if not call.is_error]


def _offer_in(out: ConciergeReply) -> Offer | None:
    """After "it isn't tracked, say 'file it'", a plain yes means: yes, read it back to me."""
    claims = [claim_to_read_back(c.name, c.facts) for c in out.tool_calls]
    return next((Offer(c["id"], read_back=False) for c in reversed(claims) if c), None)


def _give_up(history: list[MessageParam], out: ConciergeReply, text: str) -> ConciergeReply:
    """End the turn with a fixed reply, in place of what Claude sent.

    That can be empty or half a tool call, and the API would refuse every later message in this chat.
    """
    history[-1] = {"role": "assistant", "content": text}
    out.text = text
    return out
