"""HTTP for referrals: sample friends joining and ordering, and Maximize's side of the checks."""

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field

from ..engine.money import format_inr, rupees
from ..engine.referrals import Signals, Verdict, check, split
from .api import AccountDep, refused
from .store import AccountError
from .views import AccountView, account_view

router = APIRouter(prefix="/account/referrals", tags=["referrals"])


@router.post("/friends")
def friend_joins(account: AccountDep) -> AccountView:
    account.friend_joins()
    return account_view(account)


@router.post("/friends/{friend_id}/order")
def friend_orders(friend_id: str, account: AccountDep) -> AccountView:
    try:
        account.friend_orders(friend_id)
    except AccountError as e:
        raise refused(e) from e
    return account_view(account)


class ReviewRequest(BaseModel):
    real: bool


@router.post("/friends/{friend_id}/review")
def decide_friend(friend_id: str, req: ReviewRequest, account: AccountDep) -> AccountView:
    try:
        account.decide_friend(friend_id, real=req.real)
    except AccountError as e:
        raise refused(e) from e
    return account_view(account)


class CheckRequest(BaseModel):
    had_account: bool = False
    same_device: bool = False
    same_payment: bool = False
    same_network: bool = False
    accounts_on_device: int = Field(default=1, ge=1, le=12)
    returned: bool = False
    kept_percent: int = Field(default=3, ge=1, le=6)


@router.post("/check")
def check_referral(req: CheckRequest) -> dict[str, Any]:
    """Maximize's side of one referral: what the checks say, and where the money from a ₹4,000 order goes."""
    verdict, reasons = check(Signals(**req.model_dump(exclude={"returned", "kept_percent"})))
    # A returned order earns Maximize nothing, so there is nothing to share.
    money = split(0 if req.returned else rupees(4_000), kept_percent=str(req.kept_percent))
    paid = verdict is not Verdict.REFUSE
    return {
        "verdict": verdict.value,
        "reasons": [{"text": r.text, "basis": r.basis} for r in reasons],
        "kept": format_inr(money.kept),
        "each": format_inr(money.each if paid else 0),
        "left": format_inr(money.left if paid else money.kept),
        "each_percent_of_kept": money.each * 100 // money.kept if paid and money.kept else 0,
    }
