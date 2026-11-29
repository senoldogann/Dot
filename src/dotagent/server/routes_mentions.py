"""Routes of Your posts (item 2144): the owner's own posts on X and LinkedIn as tasks. The settings (the switch, the
handles, the trigger, how often), how each platform's looks go and the posts taken; and Check now. Behind the API's
token like the rest.

A handle names whose posts run as the owner's words, so it is a way into Dot: a phone may read it, switch the looks on
or off, change the trigger and the minutes and check now, but a handle is set or changed on the Mac alone
(:func:`~dotagent.server.guard.refuse_from_a_phone`), so that a phone that is taken cannot leave Dot taking an
account of the taker's as the owner after the phone is removed."""

import time

from fastapi import APIRouter, Request

from dotagent.core.types import FrozenModel
from dotagent.proactive.mentioning import LookOutcome, browser_reader, check_now
from dotagent.proactive.mentions import (
    MentionsBook,
    MentionSettings,
    MentionsRequest,
    MentionsView,
    change_book,
    checked_settings,
    mentions_view,
    read_book,
    with_settings,
)
from dotagent.server.context import ServerContext
from dotagent.server.guard import refuse_from_a_phone


class CheckResult(FrozenModel):
    """What Check now came to: each platform's look, and the page as it stands after."""

    outcomes: tuple[LookOutcome, ...]
    view: MentionsView


def mentions_router(ctx: ServerContext) -> APIRouter:
    router: APIRouter = APIRouter(prefix="/api")

    @router.get("/mentions")
    async def get_mentions() -> MentionsView:
        return mentions_view(await read_book(ctx.runtime.store))

    @router.put("/mentions")
    async def put_mentions(request: MentionsRequest, http: Request) -> MentionsView:
        """Keep the owner's settings (422 for a handle or a trigger that is not one, and for switching on with no
        handle). A handle changed by a phone is refused (403)."""
        wanted: MentionSettings = checked_settings(request)
        now: float = time.time()

        def change(kept: MentionsBook) -> MentionsBook:
            # Checked in the same write as the change, so no other change slips between the look and the write.
            if (wanted.x_handle, wanted.linkedin_handle) != (kept.settings.x_handle, kept.settings.linkedin_handle):
                refuse_from_a_phone(http.scope, "change whose posts Dot takes as yours")
            return with_settings(kept, wanted, now)

        return mentions_view(await change_book(ctx.runtime.store, change))

    @router.post("/mentions/check")
    async def check_mentions() -> CheckResult:
        """Look at once at each platform with a handle (409 while switched off or under the emergency stop)."""
        outcomes: tuple[LookOutcome, ...] = await check_now(ctx.runtime, ctx.manager, browser_reader(ctx.runtime))
        return CheckResult(outcomes=outcomes, view=mentions_view(await read_book(ctx.runtime.store)))

    return router
