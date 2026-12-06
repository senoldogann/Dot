"""Routes of Settings › Problems (items 919-921, 2727, :mod:`dotagent.repair`): the book of Dot's own problems, and a
look at Dot's record made by hand."""

import asyncio

from fastapi import APIRouter

from dotagent.core.errors import RepairError, RunConflict
from dotagent.core.paths import failsafe_path
from dotagent.repair.problems import BOOK_KEY, UNSETTLED, Book, Problem, read_book
from dotagent.server.context import ServerContext
from dotagent.server.views import ProblemView, RepairView


def repair_router(ctx: ServerContext) -> APIRouter:
    router: APIRouter = APIRouter(prefix="/api")

    async def view() -> RepairView:
        config = ctx.runtime.config.repair
        book: Book = read_book(await ctx.runtime.store.kv_get(BOOK_KEY))
        shown: list[Problem] = sorted(
            book.problems, key=lambda problem: (problem.status not in UNSETTLED, -problem.count, -problem.last_at)
        )
        return RepairView(
            time=config.time,
            least_seen=config.least_seen,
            looked_at=book.looked_at,
            problems=[
                ProblemView(
                    id=problem.id,
                    kind=problem.kind,
                    title=problem.title,
                    evidence=list(problem.evidence),
                    count=problem.count,
                    first_at=problem.first_at,
                    last_at=problem.last_at,
                    open=problem.status in UNSETTLED,
                    note=problem.note,
                )
                for problem in shown
            ],
        )

    @router.get("/repair")
    async def repair() -> RepairView:
        return await view()

    @router.post("/repair/look")
    async def repair_look() -> RepairView:
        """Look at Dot's record now and answer with the book as it stands. Refused (409) with no scheduler (a daemon
        started without one); a look that fails is logged and answered as a failure, the book as it was."""
        if ctx.scheduler is None:
            raise RunConflict("this daemon schedules nothing, so it makes no look at its record", {})
        if await asyncio.to_thread(failsafe_path().exists):
            raise RunConflict("the emergency stop is engaged: release it, then look again", {})
        if not await asyncio.shield(ctx.scheduler.look_now()):
            raise RepairError("the look at Dot's record failed: the daemon's log says why", {})
        return await view()

    return router
