"""``POST /api/threads/{id}/branch`` (item 2864): a chat started from a finished answer of another, which
:meth:`dotagent.store.db.Store.branch_thread` makes. Its own router, so that the chats' router, which is at its
complexity limit, does not grow."""

from fastapi import APIRouter, Response

from dotagent.server import UI_SOURCE
from dotagent.server.context import ServerContext
from dotagent.server.views import BranchRequest
from dotagent.store.db import Store
from dotagent.store.models import BranchedChat, BranchOrigin


def branch_router(ctx: ServerContext) -> APIRouter:
    router: APIRouter = APIRouter(prefix="/api")
    store: Store = ctx.runtime.store

    @router.post("/threads/{thread_id}/branch", status_code=201)
    async def branch_chat(thread_id: str, request: BranchRequest, response: Response) -> BranchedChat:
        """**New chat from here** (item 2864): a chat of its own with the same bot, seeded with this chat's turns up to
        and including the finished answer ``run_id`` (``Store.branch_thread`` says what is copied and what is not), its
        history to read and the taint of what it holds carried over, a session of the provider of its own, and the
        source untouched. 201 with the chat; the same ``key`` for the same answer answers 200 with the chat it made.
        404 for no chat or no such answer, 409 for an answer still being written, 422 for a task of a chat or an answer
        that did not finish."""
        made: BranchedChat = await store.branch_thread(thread_id, request.run_id, request.key, UI_SOURCE)
        if not made.created:
            response.status_code = 200
        return made

    @router.get("/threads/{thread_id}/branched-from")
    async def branched_from(thread_id: str) -> BranchOrigin | None:
        """Where the chat came from when it was started from an answer (the pages' "From <chat>" link): the source
        chat by its name now and the answer's run; ``null`` for any other chat and once the source is deleted; 404 for
        no chat."""
        await store.get_thread(thread_id)
        return await store.branch_origin(thread_id)

    return router
