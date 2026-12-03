"""The handover of the owner's iPhone to a run (item 2334, :mod:`dotagent.phone.handover`): ``GET /api/phone/lease``
says who holds the phone and which question waits, ``POST /api/phone/lease/{id}`` answers that question, and ``DELETE
/api/phone/lease`` takes the phone back.

An answer is taken only from a paired phone's own key (:func:`dotagent.server.routes_phone.asking_phone`), never the
installation's token, which a run on the Mac may read: no run hands the phone to itself. Dot Next sends Allow only
after Face ID. Taking the phone back is open to either key: it only ends a hold.
"""

import asyncio
import time

from fastapi import APIRouter, Request
from pydantic import Field

from dotagent.config_edit import set_setting
from dotagent.core.errors import NotFoundError, PhoneRefused
from dotagent.core.paths import config_path, payment_keys_path
from dotagent.core.types import FrozenModel
from dotagent.payments.keys import PaymentKeys, handover_message, phone_signed, take_message
from dotagent.phone.desk import PhoneDesk
from dotagent.phone.types import PhoneLease, TakeAsk, TakeRule
from dotagent.server.context import ServerContext
from dotagent.server.routes_phone import asking_phone
from dotagent.store.models import ThreadRecord


class HeldView(FrozenModel):
    """The run that holds the phone, how many seconds it has left and how it was given."""

    run_id: str
    left_s: int
    given: str


class AskedView(FrozenModel):
    """The question that waits: its id, the run and its chat's title, how long, and whether the run read outside
    content (the owner sees it before they allow)."""

    ask_id: str
    run_id: str
    thread_id: str
    chat: str
    minutes: int
    tainted: bool


class LeaseView(FrozenModel):
    """``enabled`` is whether ``[phone]`` is on; ``take`` the owner's setting."""

    enabled: bool
    take: TakeRule | None
    held: HeldView | None
    asked: AskedView | None


class LeaseAnswer(FrozenModel):
    """The owner's answer; an Allow carries the phone's Face ID signature over ``dot-handover:<ask id>`` (item 2342)."""

    allow: bool
    signature: str = Field(default="", max_length=4096)


class TakeSetting(FrozenModel):
    """The rule, with the phone's Face ID signature over ``dot-take:<rule>:<at>``, ``at`` a Unix second of now."""

    take: TakeRule
    at: int
    signature: str = Field(min_length=1, max_length=4096)


# How far the second a rule's signature names may be from the daemon's: a signature is taken within this and once
# (``spent``, kept as long as it could still be fresh), so a captured one cannot be sent again.
_TAKE_SKEW_S: int = 300
_NOT_THE_OWNER: str = (
    "this needs the Face ID of a phone that approves payments (Dot Next asks it); a paired phone's key alone is not "
    "the owner"
)


async def _asked_view(ctx: ServerContext, ask: TakeAsk) -> AskedView:
    thread: ThreadRecord = await ctx.runtime.store.get_thread(ask.thread_id)
    return AskedView(
        ask_id=ask.id,
        run_id=ask.run_id,
        thread_id=ask.thread_id,
        chat=thread.title,
        minutes=ask.minutes,
        tainted=ask.tainted,
    )


def _desk(ctx: ServerContext) -> PhoneDesk:
    desk: PhoneDesk | None = ctx.runtime.phone
    if desk is None:
        raise NotFoundError("the iPhone is off: [phone] enabled is false", {})
    return desk


def phone_lease_router(ctx: ServerContext) -> APIRouter:
    router: APIRouter = APIRouter(prefix="/api")
    keys: PaymentKeys = PaymentKeys(payment_keys_path())
    # What a rule's signatures signed (phone, rule, second), by when it was taken (item 2342): each is taken once.
    spent: dict[str, float] = {}

    async def _signed(phone: str, message: bytes, signature: str) -> bool:
        """Whether the registered Face ID key of ``phone`` signed ``message`` (item 2342)."""
        return phone_signed(await asyncio.to_thread(keys.read), phone, message, signature)

    async def view() -> LeaseView:
        desk: PhoneDesk | None = ctx.runtime.phone
        if desk is None:
            return LeaseView(enabled=False, take=None, held=None, asked=None)
        # A hold whose time is up ends here too (item 2494): the phone asks while it shows the hold.
        await desk.handover.expire()
        lease: PhoneLease | None = desk.handover.lease
        ask: TakeAsk | None = desk.handover.waiting
        held: HeldView | None = None
        if lease is not None:
            held = HeldView(
                run_id=lease.run_id,
                left_s=max(0, int(lease.until - desk.now())),
                given=lease.given,
            )
        return LeaseView(
            enabled=True,
            take=desk.config.take,
            held=held,
            asked=None if ask is None else await _asked_view(ctx, ask),
        )

    @router.get("/phone/lease")
    async def lease_state() -> LeaseView:
        return await view()

    @router.post("/phone/lease/{ask_id}")
    async def answer(ask_id: str, body: LeaseAnswer, http: Request) -> LeaseView:
        """The owner's answer from a paired phone; 404 when no such question waits (answered, or its run gave up)."""
        phone: str = asking_phone(http)
        if body.allow and not await _signed(phone, handover_message(ask_id), body.signature):
            raise PhoneRefused(_NOT_THE_OWNER, {"ask": ask_id})
        _desk(ctx).handover.answer(ask_id, body.allow, phone)
        return await view()

    @router.put("/phone/take")
    async def set_take(body: TakeSetting, http: Request) -> LeaseView:
        """The owner's ``[phone] take``, written to their config and used from the next hold on. Only a paired
        phone's key may change it (Dot Next asks Face ID first): a run that reads the installation's token could
        otherwise set the phone to be taken unasked."""
        phone: str = asking_phone(http)
        now: float = time.time()
        for old, at in tuple(spent.items()):
            if now - at > 2 * _TAKE_SKEW_S:
                del spent[old]
        # Kept by what was signed, not by the signature's bytes, which ECDSA lets be written more than one way; held
        # while the signature is judged, so that two sends at once cannot both pass, and let go when it does not hold,
        # so that a forged one cannot use up the owner's.
        signed_what: str = f"{phone}:{body.take}:{body.at}"
        if abs(now - body.at) > _TAKE_SKEW_S or signed_what in spent:
            raise PhoneRefused(_NOT_THE_OWNER, {"take": body.take})
        spent[signed_what] = now
        if not await _signed(phone, take_message(body.take, body.at), body.signature):
            del spent[signed_what]
            raise PhoneRefused(_NOT_THE_OWNER, {"take": body.take})
        desk: PhoneDesk = _desk(ctx)
        await asyncio.to_thread(set_setting, config_path(), "phone", "take", body.take)
        desk.set_take(body.take)
        return await view()

    @router.delete("/phone/lease")
    async def take_back() -> LeaseView:
        """The owner takes the phone back: the hold ends and a question that waits is answered no."""
        await _desk(ctx).handover.take_back()
        return await view()

    return router
