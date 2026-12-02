"""The tools of a share run (item 2356), the run that publishes a post card the owner pressed Share on.

None of them takes words from the model: ``share_compose`` writes the card's words as they were stored, either in the
platform's compose address or into the composer the run names by its ref; ``share_click`` presses one element; and
``post_shared`` takes only the post's address, which must be a post of the owner's handle on that platform whose page
shows those words. Each is refused outside the run of a share that is at work. The clicks and the writing go through
``browser_act``'s and ``browser_open``'s own checks, so the policy weighs them as it weighs any click or page."""

from collections.abc import Awaitable, Callable
from urllib.parse import parse_qs, urlsplit

from pydantic import ValidationError

from dotagent.browser.safety import hides_secrets, url_flags
from dotagent.browser.types import TextView
from dotagent.core.errors import RunConflict, ToolInputError
from dotagent.core.types import JsonObject
from dotagent.llm.types import ToolSpec
from dotagent.policy.types import ActionInfo
from dotagent.posts.shares import (
    PLATFORMS,
    POST_DRAFT_SETTLED_EVENT,
    compose_address,
    composer_page,
    page_key,
    permalink_problem,
    settled_data,
    text_shown,
)
from dotagent.store.models import PostShareRecord
from dotagent.tools.base import (
    SHARE_MODES,
    PreparedCall,
    RegisteredTool,
    ToolArgs,
    ToolResult,
    describe_validation_error,
    fail,
    make_live_tool,
    mark_untrusted,
    ok,
)
from dotagent.tools.context import ToolContext
from dotagent.tools.schema import tool_parameters_schema

SHARE_COMPOSE_TOOL: str = "share_compose"
SHARE_CLICK_TOOL: str = "share_click"
POST_SHARED_TOOL: str = "post_shared"
_OPEN_TOOL: str = "browser_open"
_ACT_TOOL: str = "browser_act"
# How much of the post's page is read for its words.
_PAGE_CHARS: int = 60_000
_NOT_A_SHARE: str = "is for the run that shares a post card the owner pressed Share on, and this run is not one"


class ComposeArgs(ToolArgs):
    ref: str | None = None


class ClickArgs(ToolArgs):
    ref: str


class SharedArgs(ToolArgs):
    url: str


async def _share_of(ctx: ToolContext, tool: str) -> PostShareRecord:
    """The share this run was started for, at work; anything else is refused."""
    share: PostShareRecord | None = (
        await ctx.runtime.store.post_share_of_run(ctx.run_id) if ctx.mode == "share" else None
    )
    if share is None:
        raise ToolInputError(f"{tool} {_NOT_A_SHARE}", {"tool": tool, "run_id": ctx.run_id})
    if share.state != "sharing":
        raise ToolInputError(f"the share is {share.state}: there is nothing more to do", {"share_id": share.id})
    return share


async def _through(tool: str, raw: JsonObject, ctx: ToolContext) -> PreparedCall:
    """The call of the browser's own ``tool`` with ``raw``, prepared (and so classified) as that tool prepares it."""
    return await ctx.runtime.registry.tools[tool].prepare(raw, ctx)


type Prepare = Callable[[JsonObject, ToolContext], Awaitable[PreparedCall]]


def _args[A: ToolArgs](model: type[A], tool: str, raw: JsonObject) -> A:
    try:
        return model.model_validate(raw)
    except ValidationError as exc:
        raise ToolInputError(
            describe_validation_error(tool, exc, tool_parameters_schema(model)), {"tool": tool, "received": raw}
        ) from exc


def _wrapped(name: str, description: str, args: type[ToolArgs], prepare: Prepare) -> RegisteredTool:
    return RegisteredTool(
        spec=ToolSpec(name=name, description=description, parameters=tool_parameters_schema(args)),
        modes=SHARE_MODES,
        parallel_safe=False,
        timeout_s=120.0,
        prepare=prepare,
    )


def _compose_tool() -> RegisteredTool:
    async def prepare(raw: JsonObject, ctx: ToolContext) -> PreparedCall:
        args: ComposeArgs = _args(ComposeArgs, SHARE_COMPOSE_TOOL, raw)
        share: PostShareRecord = await _share_of(ctx, SHARE_COMPOSE_TOOL)
        if args.ref is not None:
            return await _through(
                _ACT_TOOL, {"steps": [{"action": "insert", "ref": args.ref, "text": share.text}]}, ctx
            )
        address: str | None = compose_address(share.platform, share.handle, share.text, share.reply_to_url)
        if address is not None:
            return await _through(_OPEN_TOOL, {"url": address}, ctx)
        opened: PreparedCall = await _through(
            _OPEN_TOOL, {"url": composer_page(share.platform, share.handle, share.reply_to_url)}, ctx
        )

        async def run(context: ToolContext) -> ToolResult:
            result: ToolResult = await opened.run(context)
            note: str = (
                f"{PLATFORMS[share.platform].name} has no address that opens its composer with the words: open the "
                "composer on this page with share_click, then call share_compose with the ref of its text box."
            )
            return result.model_copy(update={"text": f"{note}\n{result.text}"})

        return PreparedCall(action=opened.action, run=run, weighed=opened.weighed)

    return _wrapped(
        SHARE_COMPOSE_TOOL,
        "Open the platform's composer holding the post's words, as the owner saw them; with ref, write those words "
        "into that text box instead (where the platform has no compose address, or a reply's box). It never takes "
        "words from you.",
        ComposeArgs,
        prepare,
    )


def _click_tool() -> RegisteredTool:
    async def prepare(raw: JsonObject, ctx: ToolContext) -> PreparedCall:
        args: ClickArgs = _args(ClickArgs, SHARE_CLICK_TOOL, raw)
        share: PostShareRecord = await _share_of(ctx, SHARE_CLICK_TOOL)
        # A composer someone else filled (a link on the page to a compose address with other words) is never pressed:
        # the words a page's address carries must be the card's own.
        carried: list[str] = parse_qs(urlsplit(ctx.browser.current_url(ctx.thread_id) or "").query).get("text", [])
        if any(words != share.text for words in carried):
            raise ToolInputError(
                "this page's composer was filled with other words than the post's: open it again with share_compose",
                {"share_id": share.id},
            )
        clicked: PreparedCall = await _through(_ACT_TOOL, {"steps": [{"action": "click", "ref": args.ref}]}, ctx)
        # One press, at most one publication: a second public action (a Post again, a repost, a reply elsewhere) in
        # the same share run is refused, so neither a retry nor a page's words can post the card twice.
        if "public_post" in clicked.action.flags and await ctx.runtime.store.run_flagged(ctx.run_id, "public_post"):
            raise ToolInputError(
                "this share run has already pressed a public action once: find the post and call post_shared with "
                "its address, or end and say what happened",
                {"share_id": share.id},
            )
        return clicked

    return _wrapped(
        SHARE_CLICK_TOOL,
        "Click one element of the page by its ref from the latest snapshot: the composer's button, Post or Reply, a "
        "post's link.",
        ClickArgs,
        prepare,
    )


def _shared_tool() -> RegisteredTool:
    async def classify(args: SharedArgs, ctx: ToolContext) -> ActionInfo:
        share: PostShareRecord = await _share_of(ctx, POST_SHARED_TOOL)
        problem: str | None = permalink_problem(args.url, share.platform, share.handle)
        if problem is not None:
            raise ToolInputError(f"{args.url} is not the post's address: {problem}", {"url": args.url})
        return ActionInfo(
            tool=POST_SHARED_TOOL,
            kind="browser_navigate",
            risk="low",
            summary=f"Open the post at {args.url}",
            target=args.url,
            flags=url_flags(args.url),
        )

    async def run(args: SharedArgs, ctx: ToolContext) -> ToolResult:
        share: PostShareRecord = await _share_of(ctx, POST_SHARED_TOOL)
        if page_key(ctx.browser.current_url(ctx.thread_id) or "") != page_key(args.url):
            await ctx.browser.open_url(ctx.thread_id, args.url, hides_secrets(ctx.approvals))
        page: TextView = await ctx.browser.read_text(ctx.thread_id, None, 0, _PAGE_CHARS)
        if page_key(page.url) != page_key(args.url):
            return mark_untrusted(fail(f"{args.url} led to {page.url}: that is not the post's page"))
        if not text_shown(share.text, page.text):
            return mark_untrusted(
                fail(f"the page at {args.url} does not show the post's words: it is not the post that was shared")
            )
        try:
            shared: PostShareRecord = await ctx.runtime.store.mark_post_shared(share.id, ctx.run_id, args.url)
        except RunConflict as exc:
            return fail(exc.message)
        await ctx.runtime.bus.emit(shared.run_id, POST_DRAFT_SETTLED_EVENT, settled_data(shared), True)
        return ok(f"Shared: the post is at {args.url}.")

    return make_live_tool(
        name=POST_SHARED_TOOL,
        description=(
            "Say where the published post is: its own address under the owner's handle (a post's page, no query). Dot "
            "opens it and checks that it shows the post's words; then the share is done and the run ends."
        ),
        args_model=SharedArgs,
        modes=SHARE_MODES,
        parallel_safe=False,
        timeout_s=120.0,
        classify=classify,
        run=run,
    )


def build_share_tools() -> tuple[RegisteredTool, ...]:
    return (_compose_tool(), _click_tool(), _shared_tool())
