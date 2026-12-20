"""HTTP for the team's side: paste a store's terms, look at what Claude drafted, approve or reject."""

from typing import Annotated

import anthropic
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ..visitors import VisitorDep, visitors
from .api import AccountDep, ClaudeDep
from .store import Account, AccountError
from .terms import MAX_CHARS, SAMPLE_STORE, SAMPLE_TERMS, TermsUnreadable, brand_of, read_terms

router = APIRouter(prefix="/team", tags=["team"])


class DraftView(BaseModel):
    id: str
    kind: str
    statement: str
    quote: str
    problem: str | None
    state: str


class DeskView(BaseModel):
    store: str | None
    text: str
    drafts: list[DraftView]
    sample_store: str
    sample_terms: str


def _view(account: Account) -> DeskView:
    drafts = list(account.desk.drafts)
    return DeskView(
        store=drafts[0].brand.title() if drafts else None,
        text=account.desk.text,
        drafts=[
            DraftView(
                id=d.id, kind=d.kind, statement=d.statement, quote=d.quote, problem=d.problem, state=d.state
            )
            for d in drafts
        ],
        sample_store=SAMPLE_STORE,
        sample_terms=SAMPLE_TERMS,
    )


@router.get("/terms")
def read_desk(account: AccountDep) -> DeskView:
    return _view(account)


class TermsRequest(BaseModel):
    store: str = Field(min_length=2, max_length=60)
    text: Annotated[str, Field(min_length=40, max_length=MAX_CHARS)]


@router.post("/terms")
def draft_rules(req: TermsRequest, visitor: VisitorDep, account: AccountDep, claude: ClaudeDep) -> DeskView:
    try:
        brand = brand_of(req.store)
    except AccountError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    desk = account.desk  # kept, so "Start over" while Claude reads leaves the new desk empty
    with visitors.working(visitor):
        visitors.spend(visitor, "terms")
        try:
            drafts = read_terms(claude, brand, req.text)
        except TermsUnreadable as e:
            raise HTTPException(status_code=502, detail="Claude's drafts couldn't be used. Try again") from e
        except anthropic.AnthropicError as e:
            raise HTTPException(status_code=502, detail="Claude isn't available right now") from e
    if not drafts:
        raise HTTPException(status_code=422, detail="No cashback rules were found in that text")
    try:
        desk.put(brand, req.text, drafts)
    except AccountError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    return _view(account)


class Decision(BaseModel):
    approve: bool


@router.post("/terms/{draft_id}")
def decide(draft_id: str, req: Decision, account: AccountDep) -> DeskView:
    try:
        account.desk.decide(draft_id, approve=req.approve, today=account.today())
    except AccountError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    return _view(account)
