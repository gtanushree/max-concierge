"""Minimal client for TypeSafe's Jev decision model (https://docs.typesafe.ai).

One call: POST /v1/systemone with a `state` and typed `questions`; each answer comes back under its
question id. We only use Choice ({choice, probabilities, confidence}).
"""

import os
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import httpx2 as httpx

API_URL = "https://api.typesafe.ai/v1/systemone"
DEFAULT_MODEL = "jev-latest"
# Routing sits in front of every chat message, so a slow answer is worse than no answer.
TIMEOUT_SECONDS = 3.0


class JevError(Exception):
    """Jev could not answer (network, auth, bad response). Callers fall back; chat must not fail."""


@dataclass(frozen=True, slots=True)
class ChoiceAnswer:
    choice: str
    probabilities: dict[str, float]

    @property
    def probability(self) -> float:
        """Probability of the chosen option: what to threshold on before acting (TypeSafe's guidance)."""
        return self.probabilities.get(self.choice, 0.0)


def choice(instructions: str, criteria: Mapping[str, Any]) -> dict[str, Any]:
    return {"type": "choice", "instructions": instructions, "criteria": criteria}


class JevClient:
    def __init__(self, api_key: str, model: str = DEFAULT_MODEL, http: httpx.Client | None = None) -> None:
        self._model = model
        self._http = http or httpx.Client(timeout=TIMEOUT_SECONDS)
        self._headers = {"Authorization": f"Bearer {api_key}"}

    @classmethod
    def from_env(cls) -> "JevClient | None":
        """A client if TYPESAFE_API_KEY is set, else None (routing is then skipped)."""
        key = os.environ.get("TYPESAFE_API_KEY", "").strip()
        return cls(key) if key else None

    def ask(self, state: object, questions: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
        """Raw answers keyed by question id. Raises JevError on any failure."""
        try:
            response = self._http.post(
                API_URL,
                headers=self._headers,
                json={"state": state, "model": self._model, "questions": questions},
            )
            response.raise_for_status()
            answers = response.json()["answers"]
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as e:
            raise JevError(f"Jev request failed: {e}") from e
        if not isinstance(answers, dict) or set(answers) != set(questions):
            raise JevError("Jev response is missing answers")
        return answers


def parse_choice(raw: dict[str, Any], options: dict[str, str]) -> ChoiceAnswer:
    """Validate a Choice answer against the options we asked about."""
    try:
        picked = raw["choice"]
        probabilities = {str(k): float(v) for k, v in raw["probabilities"].items()}
    except (KeyError, TypeError, ValueError, AttributeError) as e:
        raise JevError(f"Malformed choice answer: {raw!r}") from e
    if picked not in options or set(probabilities) - set(options):
        raise JevError(f"Choice answer outside the options: {raw!r}")
    return ChoiceAnswer(choice=picked, probabilities=probabilities)
