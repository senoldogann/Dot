"""``GET /api/system/stats`` (item 2834): the Mac's processor load, memory and disk
(:mod:`dotagent.server.macstats`), for the details panel's "Mac at a glance". It answers behind the guard like every
route of ``/api``, to the installation's token and to a paired phone's key (a read, and no secret in it); a reading
that failed is a fault of the Mac's tools, answered 500 with its words."""

from fastapi import APIRouter

from dotagent.server.macstats import MacStats, MacStatsReader


def mac_stats_router(reader: MacStatsReader | None = None) -> APIRouter:
    """The route; ``reader`` is the one that keeps the answers (a test gives its own)."""
    router: APIRouter = APIRouter(prefix="/api")
    keeper: MacStatsReader = reader if reader is not None else MacStatsReader()

    @router.get("/system/stats")
    async def mac_stats() -> MacStats:
        """The Mac's load now, kept for two seconds."""
        return await keeper.stats()

    return router
