"""HTTP for the chat: one answer at a time, or streamed so a call can fill the silence."""

import json
import logging
from collections.abc import Callable
from concurrent.futures import Future
from functools import cache
from queue import SimpleQueue
from threading import Thread
from typing import Annotated, Any

import anthropic
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from ..account.api import file_claim, get_claude
from ..account.store import AccountError
from ..visitors import Conversation, Prepared, Visitor, VisitorDep, visitors, worker_only
from .agent import Concierge
from .jev import JevClient
from .lines import Language
from .router import JevRouter, Route

logger = logging.getLogger("max")
router = APIRouter(prefix="/chat", tags=["chat"])


@cache
def _jev() -> JevClient | None:
    return JevClient.from_env()  # skipped when TYPESAFE_API_KEY isn't set


def get_concierge(visitor: VisitorDep) -> Concierge:
    """Max, with this visitor's orders and rulebook."""
    account, jev = visitor.account, _jev()
    rules = account.desk.registry()

    def file(order_id: str) -> bool:
        try:
            file_claim(account, order_id)
        except AccountError:
            return False
        return True

    return Concierge(
        get_claude(),
        rules,
        today=account.today,
        router=JevRouter(jev, rules) if jev else None,
        user=account.snapshot,
        file_claim=file,
    )


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    conversation_id: str | None = None
    language: Language | None = None  # picked on the page; what the user writes still comes first


class Card(BaseModel):
    """What the engine answered, for the screen to draw. Numbers on it never pass through a model."""

    tool: str
    facts: dict[str, Any]


class ChatResponse(BaseModel):
    conversation_id: str
    reply: str
    verified: bool
    model: str | None
    tools_used: list[str]
    route: str
    language: Language
    cards: list[Card]


def _prepared_route(conversation: Conversation, message: str) -> Route | None:
    ready = conversation.prepared
    if ready is None or (ready.message, ready.turns_before) != (message, len(conversation.history)):
        return None
    return ready.route.result()


def _answer(
    req: ChatRequest, visitor: Visitor, concierge: Concierge, on_thinking: Callable[[], None] = lambda: None
) -> ChatResponse:
    conversation_id, conversation = visitor.conversation(req.conversation_id)
    with conversation.lock:
        # Work on a copy so a failed call leaves the stored conversation as it was.
        history = list(conversation.history)
        try:
            route = _prepared_route(conversation, req.message.strip())
            conversation.language = req.language or conversation.language
            result = concierge.reply(
                history,
                req.message.strip(),
                on_thinking,
                route,
                offer=conversation.offer,
                default_language=conversation.language,
            )
        except anthropic.AuthenticationError as e:
            raise HTTPException(
                status_code=503, detail="Claude API credentials are missing or invalid"
            ) from e
        except anthropic.RateLimitError as e:
            raise HTTPException(
                status_code=429, detail="Claude API is rate limited; try again shortly"
            ) from e
        except anthropic.APIStatusError as e:
            raise HTTPException(status_code=502, detail=f"Claude API error ({e.status_code})") from e
        except anthropic.APIConnectionError as e:
            raise HTTPException(status_code=502, detail="Could not reach the Claude API") from e
        conversation.history, conversation.offer = history, result.offer
    return ChatResponse(
        conversation_id=conversation_id,
        reply=result.text,
        verified=result.verified,
        model=result.model,
        tools_used=[c.name for c in result.tool_calls],
        route=result.route,
        language=result.language,
        cards=[Card(tool=c.name, facts=c.facts) for c in result.tool_calls if c.facts is not None],
    )


ConciergeDep = Annotated[Concierge, Depends(get_concierge)]


@router.post("")
def chat(req: ChatRequest, visitor: VisitorDep, concierge: ConciergeDep) -> ChatResponse:
    with visitors.working(visitor):
        visitors.spend(visitor, "message")
        return _answer(req, visitor, concierge)


class PrepareRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    conversation_id: str


@router.post("/prepare", status_code=204, dependencies=[Depends(worker_only)])
def chat_prepare(req: PrepareRequest, visitor: VisitorDep, concierge: ConciergeDep) -> None:
    """On a call: work out what is being asked while we wait to be sure the user has finished.

    Changes nothing in the conversation. If the user says more, the result is simply not used.
    """
    _, conversation = visitor.conversation(req.conversation_id)
    message = req.message.strip()
    route: Future[Route | None] = Future()
    history = conversation.history  # replaced after each turn, never changed in place
    conversation.prepared = Prepared(message, len(history), route)
    try:
        route.set_result(concierge.prepare(history, message))
    except Exception:
        logger.exception("could not prepare")
        route.set_result(None)  # the turn will route as usual


@router.post("/stream")
def chat_stream(req: ChatRequest, visitor: VisitorDep, concierge: ConciergeDep) -> StreamingResponse:
    """The same answer as /chat, as one JSON object per line: `thinking` first if it will take a moment."""
    if req.conversation_id is not None:
        visitor.conversation(req.conversation_id)  # an unknown conversation is still a plain 404
    visitors.start_work(visitor)
    try:
        visitors.spend(visitor, "message")
    except HTTPException:
        visitors.end_work(visitor)
        raise
    events: SimpleQueue[dict[str, Any] | None] = SimpleQueue()

    def work() -> None:
        try:
            response = _answer(req, visitor, concierge, on_thinking=lambda: events.put({"type": "thinking"}))
            events.put({"type": "reply", **response.model_dump()})
        except HTTPException as e:
            events.put({"type": "error", "detail": e.detail})
        except Exception:
            logger.exception("chat failed")
            events.put({"type": "error", "detail": "Something went wrong"})
        finally:
            visitors.end_work(visitor)
            events.put(None)

    Thread(target=work, daemon=True).start()
    lines = (json.dumps(event, ensure_ascii=False) + "\n" for event in iter(events.get, None))
    return StreamingResponse(lines, media_type="application/x-ndjson")
