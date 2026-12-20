"""The API: puts the parts together, and serves the rulebook and the saved scorecard."""

import logging
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import Response

from .account.api import router as account_router
from .account.referrals_api import router as referrals_router
from .account.terms_api import router as terms_router
from .concierge.api import router as chat_router
from .engine.rules import Rule
from .visitors import VisitorDep
from .voice.api import router as voice_router

logging.basicConfig(level=logging.WARNING)
logging.getLogger("max").setLevel(logging.INFO)  # timings and checks only: never what was said

SCORECARD = Path(__file__).with_name("scorecard.json")

app = FastAPI(title="Max Concierge (concept demo)", version="0.1.0")
for router in (account_router, referrals_router, terms_router, chat_router, voice_router):
    app.include_router(router)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/rules")
def list_rules(visitor: VisitorDep) -> list[Rule]:
    """The rulebook, with any rules this visitor has approved."""
    return visitor.account.desk.registry().all()


@app.get("/scorecard")
def scorecard() -> Response:
    """The latest saved run of `evals/scorecard.py`."""
    return Response(SCORECARD.read_bytes(), media_type="application/json")
