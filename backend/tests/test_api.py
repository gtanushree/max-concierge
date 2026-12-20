import json
from collections.abc import Callable
from typing import Any, cast

import anthropic
import httpx2 as httpx
import pytest
from fastapi.testclient import TestClient
from livekit import api

from app.concierge.agent import ConciergeReply
from app.concierge.api import get_concierge
from app.concierge.prompts import DATE_PREFIX
from app.concierge.router import Route
from app.main import app
from app.visitors import LOCAL, Conversation, visitors

client = TestClient(app)
conversations = visitors.get(LOCAL).conversations  # no password in tests, so everyone is this visitor


def test_health() -> None:
    assert client.get("/health").json() == {"status": "ok"}


def test_rules_list_includes_kind_and_source() -> None:
    rules = {r["id"]: r for r in client.get("/rules").json()}
    assert rules["R-201"]["terms"] == {"before_day_of_following_month": 10, "kind": "claim_deadline"}
    assert rules["R-201"]["evidence"] == "V"
    assert rules["R-201"]["source"]["url"].startswith("https://")


# --- chat (fake concierge: no Claude calls) -----------------------------------------------------


class FakeConcierge:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.routes: list[Route | None] = []

    def prepare(self, history: list[Any], user_text: str) -> Route | None:
        return Route("line", f"prepared for {user_text}", line="thanks")

    def reply(
        self,
        history: list[Any],
        user_text: str,
        on_thinking: Callable[[], None] = lambda: None,
        route: Route | None = None,
        **_: Any,
    ) -> ConciergeReply:
        self.routes.append(route)
        on_thinking()
        if self.error:
            history.append({"role": "user", "content": user_text})  # must not be kept after a failure
            raise self.error
        history.append({"role": "user", "content": user_text})
        history.append({"role": "assistant", "content": "ok"})
        return ConciergeReply(text=f"echo: {user_text}", verified=True, model="claude-haiku-5-5")


def use(fake: FakeConcierge) -> None:
    app.dependency_overrides[get_concierge] = lambda: fake


def test_chat_keeps_the_conversation() -> None:
    use(FakeConcierge())
    try:
        first = client.post("/chat", json={"message": "hi"}).json()
        assert first["reply"] == "echo: hi" and first["verified"] is True
        cid = first["conversation_id"]
        client.post("/chat", json={"message": "again", "conversation_id": cid})
        assert len(conversations[cid].history) == 4
        assert client.post("/chat", json={"message": "x", "conversation_id": "nope"}).status_code == 404
        assert client.post("/chat", json={"message": ""}).status_code == 422
    finally:
        app.dependency_overrides.clear()


def test_chat_maps_api_errors_and_keeps_history_clean() -> None:
    request = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    auth = anthropic.AuthenticationError("bad key", response=httpx.Response(401, request=request), body=None)
    use(FakeConcierge())
    try:
        cid = client.post("/chat", json={"message": "hi"}).json()["conversation_id"]
        use(FakeConcierge(error=auth))
        r = client.post("/chat", json={"message": "again", "conversation_id": cid})
        assert r.status_code == 503
        assert len(conversations[cid].history) == 2  # the failed turn left no trace
        use(FakeConcierge(error=anthropic.APIConnectionError(request=request)))
        assert client.post("/chat", json={"message": "x"}).status_code == 502
    finally:
        app.dependency_overrides.clear()


def test_chat_stream_says_thinking_then_the_same_reply() -> None:
    use(FakeConcierge())
    try:
        cid = client.post("/chat", json={"message": "hi"}).json()["conversation_id"]
        r = client.post("/chat/stream", json={"message": "again", "conversation_id": cid})
        events = [json.loads(line) for line in r.text.splitlines()]
        assert [e["type"] for e in events] == ["thinking", "reply"]
        assert events[1]["reply"] == "echo: again" and events[1]["conversation_id"] == cid
        assert len(conversations[cid].history) == 4
        unknown = client.post("/chat/stream", json={"message": "x", "conversation_id": "nope"})
        assert unknown.status_code == 404
        use(FakeConcierge(error=RuntimeError("secret detail")))
        broken = client.post("/chat/stream", json={"message": "x"}).text.splitlines()
        assert json.loads(broken[-1]) == {"type": "error", "detail": "Something went wrong"}
    finally:
        app.dependency_overrides.clear()


def test_early_routing_is_used_only_for_the_same_message_and_moment() -> None:
    fake = FakeConcierge()
    use(fake)
    try:
        cid = client.post("/chat", json={"message": "hi"}).json()["conversation_id"]

        def prepare(message: str) -> None:
            r = client.post("/chat/prepare", json={"message": message, "conversation_id": cid})
            assert r.status_code == 204

        def say(message: str) -> Route | None:
            client.post("/chat", json={"message": message, "conversation_id": cid})
            return fake.routes[-1]

        prepare("Myntra ka")
        assert len(conversations[cid].history) == 2  # nothing said yet
        assert say("Myntra ka cashback nahi aaya") is None  # they went on talking
        prepare("thanks")
        ready = say("thanks")
        assert ready is not None and ready.reason == "prepared for thanks"
        assert say("thanks") is None  # the same words later in the chat are a new question
    finally:
        app.dependency_overrides.clear()


# --- voice token ------------------------------------------------------------------------------------


def test_voice_token_opens_one_room_and_names_only_our_agent(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LIVEKIT_URL", "wss://example.livekit.cloud")
    monkeypatch.setenv("LIVEKIT_API_KEY", "key")
    monkeypatch.setenv("LIVEKIT_API_SECRET", "s" * 40)
    r = client.post("/voice/token", json={}).json()
    claims = api.TokenVerifier("key", "s" * 40).verify(r["token"])
    assert claims.video is not None and claims.video.room_join and claims.video.room.startswith("max-")
    assert not claims.video.room_admin
    assert claims.room_config is not None
    (agent,) = claims.room_config.agents
    assert agent.agent_name == "max-concierge"
    assert json.loads(agent.metadata) == {
        "visitor": LOCAL,
        "conversation_id": r["conversation_id"],
        "resumed": False,
        "language": "hinglish",
    }
    assert r["conversation_id"] in conversations
    assert "s" * 40 not in json.dumps(r)


def test_a_call_carries_on_in_the_language_of_the_chat(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("LIVEKIT_URL", "LIVEKIT_API_KEY", "LIVEKIT_API_SECRET"):
        monkeypatch.setenv(name, "x" * 40)
    said = [{"type": "text", "text": f"{DATE_PREFIX}2026-12-19\n\nwhen is my last day to claim?"}]
    conversations["en-chat"] = Conversation(history=[{"role": "user", "content": cast(Any, said)}])
    token = client.post("/voice/token", json={"conversation_id": "en-chat"}).json()["token"]
    config = api.TokenVerifier("x" * 40, "x" * 40).verify(token).room_config
    assert config is not None
    meta = json.loads(config.agents[0].metadata)
    assert meta["language"] == "en" and meta["resumed"] is True


def test_voice_token_without_keys_is_a_clear_error(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("LIVEKIT_URL", "LIVEKIT_API_KEY", "LIVEKIT_API_SECRET"):
        monkeypatch.delenv(name, raising=False)
    assert client.post("/voice/token", json={}).status_code == 503
