"""The asks of Dot to the Dot Next app (item 2051, :mod:`dotagent.phone.asks`): ``GET /api/phone/asks/next`` waits for
the next ask meant for the phone that calls it, and ``POST /api/phone/asks/{id}`` takes its answer. Only a paired
phone's own key reaches them (:func:`dotagent.server.routes_phone.asking_phone`): an ask is one phone's."""

from fastapi import APIRouter, Request, Response
from pydantic import ValidationError

from dotagent.core.errors import InvalidValueError
from dotagent.phone.asks import POLL_S, AnswerBody, PhoneAsk
from dotagent.server.context import ServerContext
from dotagent.server.routes_phone import asking_phone


def phone_asks_router(ctx: ServerContext) -> APIRouter:
    router: APIRouter = APIRouter(prefix="/api")

    @router.get("/phone/asks/next", response_model=None)
    async def next_ask(http: Request, now: bool = False) -> PhoneAsk | Response:
        """The next ask for this phone, or 204 after :data:`POLL_S` with none; the phone asks again at once while Dot
        Next is on its screen. With ``now=1``, it takes an already waiting ask without long polling."""
        phone_id: str = asking_phone(http)
        link = ctx.runtime.phone_link
        ask: PhoneAsk | None = (
            link.take_next(phone_id) if now else await link.next_ask(phone_id, POLL_S, http.is_disconnected)
        )
        return Response(status_code=204) if ask is None else ask

    @router.post("/phone/asks/{ask_id}", status_code=204)
    async def answer_ask(ask_id: str, http: Request) -> None:
        """The phone's answer to one of its asks: 404 when the ask is not this phone's or no longer waits (its run gave
        up); 422 when the answer cannot be read (of another kind, or times not as the contract says), which ends the
        run's wait at once with words that say so, rather than leaving it to wait for an answer that will not come."""
        phone_id: str = asking_phone(http)
        try:
            body: AnswerBody = AnswerBody.model_validate_json(await http.body())
        except ValidationError as error:
            ctx.runtime.phone_link.unreadable(phone_id, ask_id, "times or fields not as Dot asked")
            raise InvalidValueError(
                "the answer cannot be read", {"ask": ask_id, "errors": error.error_count()}
            ) from error
        ctx.runtime.phone_link.answer(phone_id, ask_id, body.answer)

    return router
