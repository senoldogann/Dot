"""Routes of the owner's Share and Discard on a post card (item 2356, :mod:`dotagent.posts.service`): a press names the
card by its run, its ``cards_shown`` event and its place there; a queued share is cancelled, a failed one tried again.
Each change is told to the card as a ``post_draft_settled`` event on the card's run."""

from typing import Literal

from fastapi import APIRouter, Request
from pydantic import Field

from dotagent.core.errors import ConfigError
from dotagent.core.types import FrozenModel
from dotagent.posts.service import PostShares
from dotagent.server.context import ServerContext
from dotagent.server.guard import refuse_from_a_phone
from dotagent.store.models import PostShareRecord


class PostShareRequest(FrozenModel):
    """The owner's press on a post card: ``share`` or ``discard``; ``handle`` is their yes to "Post as @…?" where no
    account of theirs is set for the platform yet."""

    run_id: str = Field(min_length=1, max_length=64)
    event_id: int = Field(ge=1)
    card_index: int = Field(ge=0, le=5)
    action: Literal["share", "discard"]
    handle: str | None = Field(default=None, max_length=101)


def post_shares_router(ctx: ServerContext) -> APIRouter:
    router: APIRouter = APIRouter(prefix="/api")

    def service() -> PostShares:
        if ctx.post_shares is None:
            raise ConfigError("this server shares no post cards: it runs without the daemon's post shares", {})
        return ctx.post_shares

    @router.post("/post-shares")
    async def press(request: PostShareRequest, http: Request) -> PostShareRecord:
        """Share the card (queued for its time on the platform) or discard it; 409 when the card was pressed already,
        422 when it cannot be shared (pictures, hidden characters, another account, no account of the owner's set).
        The account Dot posts with is chosen on the Mac (403 from a phone), as whose posts Dot takes as the owner's
        is (``routes_mentions``): a phone that is taken cannot leave Dot posting as an account of the taker's."""
        if request.handle is not None:
            refuse_from_a_phone(http.scope, "choose the account Dot posts with")
        if request.action == "discard":
            return await service().discard(request.run_id, request.event_id, request.card_index)
        return await service().share(request.run_id, request.event_id, request.card_index, request.handle)

    @router.post("/post-shares/{share_id}/cancel")
    async def cancel(share_id: str) -> PostShareRecord:
        """Take a queued share back to the card's draft; 409 when its run started already."""
        return await service().cancel(share_id)

    @router.post("/post-shares/{share_id}/retry")
    async def retry(share_id: str) -> PostShareRecord:
        """Try a failed share again, queued for its time; 409 for a share that did not fail."""
        return await service().retry(share_id)

    return router
