"""``GET /api/standing-orders/unscheduled`` (item 2850): Dot's own list and the objectives, read-only, each with who
wrote it (:mod:`dotagent.proactive.unscheduled`). Dot's list has its own routes to put a thing on it or take one off
(the initiative card); this one changes nothing."""

from fastapi import APIRouter

from dotagent.proactive.unscheduled import UnscheduledItem, unscheduled
from dotagent.server.context import ServerContext
from dotagent.store.db import Store

# The most of each list read: far more than Dot or the owner keep on either.
_MOST: int = 200


def unscheduled_router(ctx: ServerContext) -> APIRouter:
    router: APIRouter = APIRouter(prefix="/api")
    store: Store = ctx.runtime.store

    @router.get("/standing-orders/unscheduled")
    async def get_unscheduled() -> tuple[UnscheduledItem, ...]:
        """What is on Dot's list to do or being done, then the active objectives; each says whether the owner or Dot
        wrote it. Nothing here has a trigger, and none can be added."""
        return unscheduled(
            await store.list_todos(("doing", "open"), _MOST), await store.list_objectives(("active",), _MOST)
        )

    return router
