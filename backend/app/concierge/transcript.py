"""Reading a conversation back: what the user said, and where a reply may take its numbers from."""

from collections.abc import Iterator
from typing import Any, cast

from anthropic.types import MessageParam

from .prompts import DATE_PREFIX, REWRITE_PREFIX


def user_texts(history: list[MessageParam]) -> list[str]:
    """What the user actually typed in earlier turns, oldest first (without the date line or engine facts)."""
    texts = []
    for message in history:
        content = message["content"]
        if message["role"] != "user" or isinstance(content, str):
            continue
        for block in content:
            if isinstance(block, dict) and block.get("type") == "text":
                text = str(block.get("text", ""))
                if text.startswith(DATE_PREFIX):
                    texts.append(text.split("\n\n", 1)[-1])
    return texts


def sources_of(history: list[MessageParam]) -> Iterator[str]:
    """Text the reply may take numbers from: what the user said, and tool results. Never Claude's own text."""
    for message in history:
        if message["role"] != "user":
            continue
        content = message["content"]
        if isinstance(content, str):
            yield content
            continue
        for block in content:
            if not isinstance(block, dict):
                continue
            if block.get("type") == "text" and not str(block.get("text", "")).startswith(REWRITE_PREFIX):
                yield str(block.get("text", ""))
            elif block.get("type") == "tool_result" and not block.get("is_error"):
                yield str(block.get("content", ""))


def last_exchange(history: list[MessageParam]) -> str:
    """The turn before this one, so a follow-up like "why so long?" makes sense on its own."""
    said = user_texts(history)
    reply = history[-1]["content"] if history else None
    if not said or reply is None:
        return ""
    if not isinstance(reply, str):
        reply = "".join(b.text for b in cast(list[Any], reply) if getattr(b, "type", "") == "text")
    return f"Before this, the user said: {said[-1]}\nand you replied: {reply}\n"
