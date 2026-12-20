"""Who is using the demo. Each visitor has their own account, chats and daily allowance.

On this computer there is no password and everyone is the same visitor, so the site, the extension and the
phone share one account. On a shared link, DEMO_PASSWORD is set and a signed cookie says who is who.
"""

import hashlib
import hmac
import os
import time
import uuid
from collections import Counter
from collections.abc import Iterator
from concurrent.futures import Future
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date
from threading import Lock
from typing import Annotated, Literal

from anthropic.types import MessageParam
from fastapi import Depends, HTTPException, Request

from .account.store import Account
from .concierge.agent import Offer
from .concierge.lines import Language
from .concierge.router import Route
from .engine.dates import today_in_india

COOKIE = "max_visitor"
COOKIE_DAYS = 7
LOCAL = "local"
MAX_VISITORS = 300  # the ones seen longest ago are forgotten first
MAX_CONVERSATIONS = 20  # for each visitor

# Answers being worked on at once. Each holds a thread, and the server has 40 to share.
WORKING_FOR_ONE = 4
WORKING_FOR_ALL = 24

Paid = Literal["message", "picture", "call", "terms"]
# What one visitor, and everyone together, may use in a day on a shared link. These cost money.
FOR_ONE: dict[Paid, int] = {"message": 150, "picture": 10, "call": 25, "terms": 6}
FOR_ALL: dict[Paid, int] = {"message": 600, "picture": 60, "call": 40, "terms": 40}


@dataclass(frozen=True, slots=True)
class Prepared:
    """Routing done before the user's turn was over, used only if message and history are the same."""

    message: str
    turns_before: int
    route: "Future[Route | None]"


@dataclass(slots=True)
class Conversation:
    history: list[MessageParam] = field(default_factory=list)
    # One turn at a time: on a call, the user can speak again before the last answer is finished.
    lock: Lock = field(default_factory=Lock)
    prepared: Prepared | None = None
    offer: Offer | None = None  # a claim Max offered to file in his last reply
    language: Language = "hinglish"  # used until the user's own words settle it


@dataclass(slots=True)
class Visitor:
    id: str
    account: Account = field(default_factory=Account)
    conversations: dict[str, Conversation] = field(default_factory=dict)
    last_seen: float = field(default_factory=time.monotonic)

    def conversation(self, conversation_id: str | None) -> tuple[str, Conversation]:
        if conversation_id is None:
            conversation_id = str(uuid.uuid4())
            self.conversations[conversation_id] = Conversation()
            for oldest in list(self.conversations)[:-MAX_CONVERSATIONS]:
                self.conversations.pop(oldest, None)
        conversation = self.conversations.get(conversation_id)
        if conversation is None:
            raise HTTPException(status_code=404, detail="Unknown conversation")
        return conversation_id, conversation


class Visitors:
    """Held in memory: a restart starts every visitor afresh, with the same cookie."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._visitors: dict[str, Visitor] = {}
        self._day: date | None = None
        self._used: Counter[tuple[str, Paid]] = Counter()
        self._working: Counter[str] = Counter()

    def get(self, visitor_id: str) -> Visitor:
        with self._lock:
            visitor = self._visitors.get(visitor_id)
            if visitor is None:
                if len(self._visitors) >= MAX_VISITORS:
                    del self._visitors[min(self._visitors.values(), key=lambda v: v.last_seen).id]
                visitor = self._visitors[visitor_id] = Visitor(visitor_id)
            visitor.last_seen = time.monotonic()
            return visitor

    def spend(self, visitor: Visitor, what: Paid) -> None:
        """Count one paid request, or refuse it. There is no limit on this computer."""
        if _password() is None:
            return
        with self._lock:
            today = today_in_india()
            if self._day != today:
                self._day = today
                self._used.clear()
            # A call with no messages left could only apologise.
            both: tuple[Paid, ...] = (what, "message")
            for needed in both if what == "call" else (what,):
                if (
                    self._used[visitor.id, needed] >= FOR_ONE[needed]
                    or self._used["", needed] >= FOR_ALL[needed]
                ):
                    raise HTTPException(
                        status_code=429,
                        detail="This demo has reached its limit for today. It resets at midnight",
                    )
            self._used[visitor.id, what] += 1
            self._used["", what] += 1

    def start_work(self, visitor: Visitor) -> None:
        with self._lock:
            if self._working[visitor.id] >= WORKING_FOR_ONE or self._working.total() >= WORKING_FOR_ALL:
                raise HTTPException(status_code=503, detail="Max is busy right now. Try again in a moment")
            self._working[visitor.id] += 1

    def end_work(self, visitor: Visitor) -> None:
        with self._lock:
            self._working[visitor.id] -= 1
            self._working += Counter()  # forget the zeros

    @contextmanager
    def working(self, visitor: Visitor) -> Iterator[None]:
        self.start_work(visitor)
        try:
            yield
        finally:
            self.end_work(visitor)


visitors = Visitors()


# --- who is asking ----------------------------------------------------------------------------------------


def _password() -> str | None:
    return os.environ.get("DEMO_PASSWORD") or None


def _sign(text: str) -> str:
    # Signed with the password itself, so changing it signs everyone out.
    return hmac.new((_password() or "").encode(), text.encode(), hashlib.sha256).hexdigest()


def is_password(attempt: str) -> bool:
    password = _password()
    return password is not None and hmac.compare_digest(attempt.encode(), password.encode())


def new_cookie() -> str:
    visitor_id = uuid.uuid4().hex
    return f"{visitor_id}.{_sign(f'visitor:{visitor_id}')}"


def worker_headers(visitor_id: str) -> dict[str, str]:
    """How the voice worker, which runs beside the server, speaks for the visitor on the call."""
    return {"X-Max-Visitor": visitor_id, "X-Max-Worker": _sign(f"worker:{visitor_id}")} if _password() else {}


def is_worker(request: Request) -> bool:
    visitor_id = request.headers.get("x-max-visitor", "")
    signature = request.headers.get("x-max-worker", "")
    return hmac.compare_digest(signature.encode(), _sign(f"worker:{visitor_id}").encode())


def visitor_id(request: Request) -> str | None:
    """The visitor behind a request, or None if they haven't signed in."""
    if _password() is None:
        return LOCAL
    if is_worker(request):
        return request.headers["x-max-visitor"]
    claimed, _, signature = request.cookies.get(COOKIE, "").partition(".")
    signed = hmac.compare_digest(signature.encode(), _sign(f"visitor:{claimed}").encode())
    return claimed if signed else None


def get_visitor(request: Request) -> Visitor:
    found = visitor_id(request)
    if found is None:
        raise HTTPException(status_code=401, detail="Open the demo link and sign in first")
    return visitors.get(found)


def worker_only(request: Request) -> None:
    if _password() is not None and not is_worker(request):
        raise HTTPException(status_code=403, detail="Only Max's voice uses this")


VisitorDep = Annotated[Visitor, Depends(get_visitor)]
