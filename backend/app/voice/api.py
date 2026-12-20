"""HTTP for starting a call with Max."""

import json
import os
import uuid
from datetime import timedelta

from fastapi import APIRouter, HTTPException
from livekit import api
from pydantic import BaseModel

from ..concierge.lines import Language, language_of
from ..concierge.transcript import user_texts
from ..visitors import VisitorDep, visitors
from . import AGENT_NAME

router = APIRouter(prefix="/voice", tags=["voice"])


class CallRequest(BaseModel):
    conversation_id: str | None = None
    language: Language | None = None  # picked on the page


class CallResponse(BaseModel):
    conversation_id: str
    server_url: str
    token: str


@router.post("/token")
def voice_token(req: CallRequest, visitor: VisitorDep) -> CallResponse:
    """A short-lived pass to one new room, which also asks Max's worker to join it."""
    url, key, secret = (os.environ.get(f"LIVEKIT_{n}") for n in ("URL", "API_KEY", "API_SECRET"))
    if not (url and key and secret):
        raise HTTPException(status_code=503, detail="Voice isn't set up on this server")
    conversation_id, conversation = visitor.conversation(req.conversation_id)
    visitors.spend(visitor, "call")
    # The picked language, else carry on in the chat's. A call listens in one language from start to end.
    heard = language_of(reversed(user_texts(conversation.history)), conversation.language)
    language = conversation.language = req.language or heard
    metadata = {
        "visitor": visitor.id,
        "conversation_id": conversation_id,
        "resumed": bool(conversation.history),
        "language": language,
    }
    room = f"max-{uuid.uuid4().hex[:12]}"
    token = (
        api.AccessToken(key, secret)
        .with_identity(f"user-{uuid.uuid4().hex[:8]}")
        .with_ttl(timedelta(minutes=1))  # only to join; it could also start the call again
        .with_grants(api.VideoGrants(room_join=True, room=room))
        .with_room_config(
            api.RoomConfiguration(
                empty_timeout=30,
                agents=[api.RoomAgentDispatch(agent_name=AGENT_NAME, metadata=json.dumps(metadata))],
            )
        )
        .to_jwt()
    )
    return CallResponse(conversation_id=conversation_id, server_url=url, token=token)
