"""The voice worker's line to the backend: the same chat endpoint the screen uses, so a conversation can move
between typing and talking, and every spoken answer has passed the same fact check."""

import contextlib
import json
from collections.abc import AsyncIterator
from typing import Any

import httpx2 as httpx


class Brain:
    def __init__(
        self,
        base_url: str,
        conversation_id: str,
        http: httpx.AsyncClient | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        self._http = http or httpx.AsyncClient(base_url=base_url, headers=headers, timeout=60)
        self._conversation_id = conversation_id

    async def prepare(self, message: str) -> None:
        """Let the backend start on words that may turn out to be the whole turn. Failing costs only time."""
        body = {"message": message[:2000], "conversation_id": self._conversation_id}
        with contextlib.suppress(httpx.HTTPError):
            await self._http.post("/chat/prepare", json=body)

    async def ask(self, message: str) -> AsyncIterator[dict[str, Any]]:
        """`thinking` (only when the answer takes a moment), then `reply`, `error` or `limit`."""
        body = {"message": message[:2000], "conversation_id": self._conversation_id}
        try:
            async with self._http.stream("POST", "/chat/stream", json=body) as response:
                if response.status_code == 429:
                    yield {"type": "limit"}
                    return
                if response.status_code != 200:
                    yield {"type": "error", "detail": f"backend answered {response.status_code}"}
                    return
                async for line in response.aiter_lines():
                    if line.strip():
                        yield json.loads(line)
        except (httpx.HTTPError, ValueError) as e:
            yield {"type": "error", "detail": type(e).__name__}
