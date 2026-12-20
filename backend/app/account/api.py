"""HTTP for the sample account: what the site, the browser extension and the phone demo read and change."""

from datetime import date
from functools import cache
from typing import Annotated, Any, Literal, cast

import anthropic
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from ..concierge.sample_routes import ITEMS
from ..concierge.tools import run_tool
from ..engine.claims import ClaimStatus
from ..engine.seed import STORES
from ..visitors import VisitorDep, visitors
from .screenshot import MAX_BYTES, ImageType, ReadOrder, Unreadable, read_screenshot
from .store import Account, AccountError, NotAllowed, ProofSource
from .views import REGISTRY, AccountView, OrderView, VisitInfo, account_view, assess, order_view, visit_info

router = APIRouter(prefix="/account", tags=["account"])


def get_account(visitor: VisitorDep) -> Account:
    return visitor.account


AccountDep = Annotated[Account, Depends(get_account)]


def refused(e: AccountError) -> HTTPException:
    return HTTPException(status_code=403 if isinstance(e, NotAllowed) else 422, detail=str(e))


def _known(brand: str) -> str:
    if brand not in STORES:
        raise HTTPException(status_code=404, detail="Unknown store")
    return brand


# --- reading ----------------------------------------------------------------------------------------------


@router.get("")
def read_account(account: AccountDep) -> AccountView:
    return account_view(account)


def _facts(account: Account, tool: str, args: dict[str, str]) -> dict[str, Any]:
    """The same answer Max gives in the chat, so a page and Max can never disagree."""
    result = run_tool(REGISTRY, account.today(), tool, args, account.snapshot())
    if result.facts is None:
        raise HTTPException(status_code=422, detail=result.text)
    return result.facts


@router.get("/pay")
def pay(account: AccountDep, brand: str, amount: str, item: str) -> dict[str, Any]:
    args = {"brand": brand, "order_amount_rupees": amount, "item": item}
    return _facts(account, "compare_payment_options", args)


@router.get("/cards")
def cards(account: AccountDep, brand: str, amount: str) -> dict[str, Any]:
    return _facts(account, "choose_card", {"brand": brand, "gift_card_rupees": amount})


# --- shopping and proof -----------------------------------------------------------------------------------


class VisitRequest(BaseModel):
    brand: str


@router.post("/visits")
def open_store(req: VisitRequest, account: AccountDep) -> VisitInfo:
    return visit_info(account, account.open_store(_known(req.brand)))


@router.get("/visits/{visit_id}")
def read_visit(visit_id: str, account: AccountDep) -> VisitInfo:
    try:
        return visit_info(account, account.visit(visit_id))
    except AccountError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


@router.post("/visits/{visit_id}/no-order")
def did_not_buy(visit_id: str, account: AccountDep) -> AccountView:
    try:
        account.close_visit(visit_id)
    except AccountError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    return account_view(account)


class ProtectRequest(BaseModel):
    on: bool


@router.put("/protection/{brand}")
def protect(brand: str, req: ProtectRequest, account: AccountDep) -> AccountView:
    if req.on:
        account.allow(_known(brand))
    else:
        account.withdraw(_known(brand))
    return account_view(account)


class OrderRequest(BaseModel):
    brand: str
    number: str = Field(min_length=3, max_length=60, pattern=r"^[\w\-/#. ]+$")
    amount_paise: int = Field(gt=0, le=100_000_000)
    ordered_on: date
    item: str | None = None
    source: Literal["extension", "android", "screenshot"]
    visit_id: str | None = None


@router.post("/orders")
def save_order(req: OrderRequest, account: AccountDep) -> OrderView:
    try:
        order = account.save_order(
            brand=_known(req.brand),
            number=req.number.strip(),
            amount=req.amount_paise,
            ordered_on=req.ordered_on,
            item=req.item if req.item in ITEMS else None,
            source=ProofSource(req.source),
            visit_id=req.visit_id,
        )
    except AccountError as e:
        raise refused(e) from e
    return order_view(order, account.today())


@router.delete("/orders/{order_id}")
def delete_order(order_id: str, account: AccountDep) -> AccountView:
    try:
        account.delete_order(order_id)
    except AccountError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    return account_view(account)


def file_claim(account: Account, order_id: str) -> None:
    """The one way a claim is filed, from the page or by Max. Filing it twice changes nothing."""
    order = account.order(order_id)
    if order.claimed_on is None and assess(order, account.today()).status is not ClaimStatus.FILE_NOW:
        raise AccountError("There is no claim to send for this order now")
    account.mark_claimed(order_id)


@router.post("/orders/{order_id}/claim")
def submit_claim(order_id: str, account: AccountDep) -> AccountView:
    """Records the claim in this demo. Nothing is sent to Maximize or to the store."""
    try:
        account.order(order_id)
    except AccountError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    try:
        file_claim(account, order_id)
    except AccountError as e:
        raise refused(e) from e
    return account_view(account)


@cache
def get_claude() -> anthropic.Anthropic:
    # The defaults, 10 minutes and two retries, would leave someone waiting on a stuck request.
    return anthropic.Anthropic(timeout=30, max_retries=1)


ClaudeDep = Annotated[anthropic.Anthropic, Depends(get_claude)]


@router.post("/screenshot")
async def screenshot(
    request: Request, visitor: VisitorDep, account: AccountDep, claude: ClaudeDep
) -> ReadOrder:
    """The picture is the request body. It is read once and not kept."""
    media_type = request.headers.get("content-type", "")
    if media_type not in ("image/png", "image/jpeg", "image/webp"):
        raise HTTPException(status_code=415, detail="Send a PNG, JPEG or WebP picture")
    picture = bytearray()
    async for chunk in request.stream():
        picture += chunk
        if len(picture) > MAX_BYTES:
            raise HTTPException(status_code=413, detail="That picture is too large (5 MB at most)")
    visitors.spend(visitor, "picture")
    with visitors.working(visitor):
        return await _read(claude, bytes(picture), cast(ImageType, media_type), account.today())


async def _read(claude: anthropic.Anthropic, picture: bytes, media_type: ImageType, today: date) -> ReadOrder:
    try:
        return await run_in_threadpool(read_screenshot, claude, picture, media_type, today)
    except Unreadable as e:
        raise HTTPException(
            status_code=422, detail="I can't read an order confirmation in that picture"
        ) from e
    except anthropic.AnthropicError as e:
        raise HTTPException(status_code=502, detail="The picture reader isn't available right now") from e


# --- demo controls ----------------------------------------------------------------------------------------


class ClockRequest(BaseModel):
    to: date | None = None  # None goes back to the real today


@router.put("/clock")
def set_clock(req: ClockRequest, account: AccountDep) -> AccountView:
    try:
        account.move_to(req.to or account.real_today())
    except AccountError as e:
        raise refused(e) from e
    return account_view(account)


class SignalsRequest(BaseModel):
    category_changed: bool
    failed_today: int = Field(ge=0, le=24)


@router.put("/signals")
def set_signals(req: SignalsRequest, account: AccountDep) -> AccountView:
    account.set_signals(category_changed=req.category_changed, failed_today=req.failed_today)
    return account_view(account)


@router.post("/sample-order")
def add_sample_order(account: AccountDep) -> AccountView:
    """The order the extension would have saved, for someone who hasn't added it."""
    account.add_sample_order()
    return account_view(account)


@router.post("/reset")
def reset(account: AccountDep) -> AccountView:
    account.reset()
    return account_view(account)
