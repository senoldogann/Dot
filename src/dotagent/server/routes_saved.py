"""The saved outputs (item 2858): a page a run showed that the owner kept, with an identity of its own (title, kind and
the chat it came from) and one revision after another. The owner saves a page from where it is shown; when Dot shows a
page again under the title of an output saved from that chat, it becomes the output's next revision
(:meth:`dotagent.store.db.Store.revise_saved_output`). Every revision is a page the viewers open as any shown page
(``/pages/<page_id>``, sandboxed). Restoring an earlier revision publishes it as a new current one, and names the
revision the owner saw as current, so that a restore never overwrites a change made in between (409). Deleting a chat
deletes what was saved from it. Behind the API's token like the rest."""

import asyncio
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Query, Response

from dotagent.previews.delivery import serve_asset, serve_thumbnail
from dotagent.server.context import ServerContext
from dotagent.server.views import SavedChange, SavedRestore, SaveRequest
from dotagent.store.db import Store
from dotagent.store.models import SavedOutput, SavedOutputDetail

# The longest search read: a title is at most a page title long.
_QUERY_CHARS: int = 200


@dataclass(frozen=True)
class SavedFiles:
    store: Store
    workspace: Path

    async def file(self, output_id: str) -> Response:
        asset = await self.store.saved_asset(output_id)
        return await asyncio.to_thread(serve_asset, asset, self.workspace, self.store.image_dir)

    async def image(self, output_id: str) -> Response:
        asset = await self.store.saved_asset(output_id)
        return await asyncio.to_thread(serve_asset, asset, self.workspace, self.store.image_dir, inline=True)

    async def thumbnail(self, output_id: str) -> Response:
        asset = await self.store.saved_asset(output_id)
        return await asyncio.to_thread(serve_thumbnail, asset, self.workspace, self.store.image_dir)


def saved_router(ctx: ServerContext) -> APIRouter:
    router: APIRouter = APIRouter(prefix="/api")
    store: Store = ctx.runtime.store

    async def detail(output: SavedOutput) -> SavedOutputDetail:
        return SavedOutputDetail(output=output, revisions=tuple(await store.list_saved_revisions(output.id)))

    @router.get("/saved")
    async def list_saved(
        q: Annotated[str, Query(max_length=_QUERY_CHARS)] = "", page_id: str | None = None
    ) -> list[SavedOutput]:
        """The saved outputs, the pinned ones first, then the most lately changed. ``q`` keeps those whose title holds
        it (whatever the case); ``page_id`` those with a revision of that page, which says whether a shown page is
        saved."""
        return await store.list_saved_outputs(q, page_id)

    @router.post("/saved", status_code=201)
    async def save(request: SaveRequest, response: Response) -> SavedOutput:
        """Save a shown page: a new saved output of the chat that showed it, the page its first revision. A page that
        is already saved returns its output (200); one with the title of an output of the chat becomes its next
        revision. 404 for a page that is gone."""
        if (await store.list_saved_outputs("", request.page_id)) != []:
            response.status_code = 200
        return await store.save_page(request.page_id)

    files = SavedFiles(store, ctx.runtime.workspace)
    router.add_api_route("/saved/{output_id}/file", files.file, methods=["GET"])
    router.add_api_route("/saved/{output_id}/image", files.image, methods=["GET"])
    router.add_api_route("/saved/{output_id}/thumbnail", files.thumbnail, methods=["GET"])

    @router.get("/saved/{output_id}")
    async def get_saved(output_id: str) -> SavedOutputDetail:
        """A saved output and its revisions, the newest first; 404 for none."""
        return await detail(await store.get_saved_output(output_id))

    @router.patch("/saved/{output_id}")
    async def change_saved(output_id: str, change: SavedChange) -> SavedOutput:
        """Pin a saved output (first among the pinned) or unpin it; 404 for none."""
        return await store.pin_saved_output(output_id, change.pinned)

    @router.post("/saved/{output_id}/restore")
    async def restore_saved(output_id: str, request: SavedRestore) -> SavedOutputDetail:
        """Publish an earlier revision as the new current one (no revision is removed). The request names the revision
        the caller saw as current: another change since gives 409 and nothing is written. 404 for no such output or
        revision."""
        output: SavedOutput = await store.restore_saved_revision(output_id, request.revision, request.expected_revision)
        return await detail(output)

    @router.delete("/saved/{output_id}", status_code=204)
    async def delete_saved(output_id: str) -> None:
        """Remove a saved output with all its revisions; the chat and the page it came from stay. 404 for none."""
        await store.delete_saved_output(output_id)

    return router
