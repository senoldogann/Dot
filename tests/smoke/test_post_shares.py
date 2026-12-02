"""A post card's Share publishes it through a share run that cannot change its words (item 2356): the owner's press
through the route queues the stored card, the loop starts its run, the scripted model's share run composes and proves
the post, and the card hears it posted; a second press of the same platform waits its spacing and Cancel takes it back;
a card naming another account cannot be shared; post_shared is refused outside a share run and for an address that is
not the owner's post. Chrome is a stand-in that opens nothing and shows the card's words at the post's address."""

import asyncio
import time
from dataclasses import replace
from typing import Any

import httpx
import pytest
from starlette.types import ASGIApp, Receive, Scope, Send

from dotagent.agent.manager import RunManager
from dotagent.browser.types import PageView, TextView
from dotagent.config import AppConfig, load_default_config
from dotagent.core.types import JsonObject
from dotagent.evals import EVAL_SOURCE
from dotagent.evals.runner import SCRIPTED_MODEL, eval_config, eval_environment, scratch_home
from dotagent.evals.scripted import ScriptedProvider
from dotagent.evals.types import ScriptedCall, ScriptedTurn
from dotagent.llm.router import parse_model_ref
from dotagent.policy.types import ActionInfo
from dotagent.posts.service import PostShares
from dotagent.posts.shares import POST_DRAFT_SETTLED_EVENT
from dotagent.runtime import Runtime, close_runtime, open_runtime
from dotagent.server.app import create_app
from dotagent.server.context import ServerContext
from dotagent.server.guard import PHONE_STATE
from dotagent.store.models import AgentRecord, EventRecord, PostShareRecord, RunRecord
from dotagent.tools.base import PreparedCall, ToolResult, ok
from dotagent.tools.cards import CARDS_EVENT, SHOW_CARDS_TOOL
from dotagent.tools.context import ToolContext
from dotagent.tools.meta import FINISH_TOOL
from dotagent.tools.registry import tools_for_mode
from dotagent.tools.share import POST_SHARED_TOOL, SHARE_CLICK_TOOL, SHARE_COMPOSE_TOOL
from dotagent.tools.shell import read_login_env

pytestmark = pytest.mark.asyncio

TOKEN: str = "post-shares-token"
_PROVIDER: str = parse_model_ref(SCRIPTED_MODEL).provider
_WAIT_S: float = 60.0
TEXT: str = "Dot shares post cards now. One tap, your words, your account."
SECOND: str = "A second post, half an hour later."
POST_URL: str = "https://x.com/owner/status/1867"


def _post(text: str, handle: str) -> dict[str, Any]:
    return {"kind": "post", "platform": "x", "state": "draft", "text": text, "author": {"handle": handle}}


def _turns() -> list[ScriptedTurn]:
    return [
        # The run that drafts: post_shared is not its tool.
        ScriptedTurn(text="", calls=(ScriptedCall(tool=POST_SHARED_TOOL, arguments={"url": POST_URL}),)),
        ScriptedTurn(
            text="Two drafts for X.",
            calls=(
                ScriptedCall(
                    tool=SHOW_CARDS_TOOL,
                    arguments={"cards": [_post(TEXT, "owner"), _post(SECOND, "owner"), _post(TEXT, "someone")]},
                ),
            ),
        ),
        ScriptedTurn(
            text="", calls=(ScriptedCall(tool=FINISH_TOOL, arguments={"answer": "Drafted.", "success": True}),)
        ),
        # The share run: compose (the stored words, in X's compose address), a wrong address, then the post's own.
        ScriptedTurn(text="", calls=(ScriptedCall(tool=SHARE_COMPOSE_TOOL, arguments={}),)),
        # Post, then Post again: the second public press of one share run is refused.
        ScriptedTurn(text="", calls=(ScriptedCall(tool=SHARE_CLICK_TOOL, arguments={"ref": "e1"}),)),
        ScriptedTurn(text="", calls=(ScriptedCall(tool=SHARE_CLICK_TOOL, arguments={"ref": "e1"}),)),
        ScriptedTurn(
            text="", calls=(ScriptedCall(tool=POST_SHARED_TOOL, arguments={"url": "https://x.com/someone/status/1"}),)
        ),
        ScriptedTurn(text="", calls=(ScriptedCall(tool=POST_SHARED_TOOL, arguments={"url": POST_URL}),)),
    ]


def _config() -> AppConfig:
    config: AppConfig = eval_config(load_default_config())
    return config.model_copy(
        update={
            "posts": config.posts.model_copy(
                update={
                    "share_spacing_minutes": 30.0,
                    "accounts": config.posts.accounts.model_copy(update={"x": "owner"}),
                }
            ),
            # The share run starts as tainted as the drafting run; a press of Post is put to no review model here,
            # which would take the scripted turns, as the owner's yolo with the check off does.
            "policy": config.policy.model_copy(update={"approvals": "yolo", "yolo_taint_check": False}),
        }
    )


async def _until_ended(runtime: Runtime, run_id: str) -> RunRecord:
    deadline: float = time.monotonic() + _WAIT_S
    while time.monotonic() < deadline:
        run: RunRecord = await runtime.store.get_run(run_id)
        if run.status in ("done", "failed", "cancelled"):
            return run
        await asyncio.sleep(0.1)
    raise AssertionError(f"run {run_id} did not end in {_WAIT_S} s")


async def _settled(runtime: Runtime, run_id: str) -> list[dict[str, Any]]:
    return [
        dict(event.data)
        for event in await runtime.store.list_events(run_id, 0, 500)
        if event.kind == POST_DRAFT_SETTLED_EVENT
    ]


def _stand_in_browser(
    runtime: Runtime, monkeypatch: pytest.MonkeyPatch, page: dict[str, str], opened: list[str], pressed: list[str]
) -> None:
    """Chrome as a stand-in: an opened address is the page (``opened`` keeps each), the post's address shows the card's
    words, and every click of ``browser_act`` is Post (``pressed`` keeps each that ran)."""

    async def open_url(thread_id: str, url: str, hide_secrets: bool, *, public_only: bool = False) -> PageView:
        opened.append(url)
        page["url"] = url
        return PageView(
            tab_index=0, url=url, title="X", status=200, mode="full", body="", overlay="", overlays=0,
            offscreen_refs=0, tabs=(), notes=(),
        )  # fmt: skip

    async def read_text(thread_id: str, ref: str | None, offset: int, max_chars: int) -> TextView:
        shown: str = f"Owner @owner · now\n{TEXT}\n3 views" if page["url"] == POST_URL else "Home"
        return TextView(url=page["url"], text=shown, offset=0, total_chars=len(shown))

    async def end_of_run(thread_id: str, keep_s: float) -> None:
        return None

    async def act(raw: JsonObject, ctx: ToolContext) -> PreparedCall:
        async def run(context: ToolContext) -> ToolResult:
            pressed.append(str(raw))
            return ok("Clicked Post.")

        action: ActionInfo = ActionInfo(
            tool="browser_act", kind="browser_click", risk="medium", summary="Click Post", target=page["url"],
            flags=("public_post",),
        )  # fmt: skip
        return PreparedCall(action=action, run=run)

    runtime.registry.tools["browser_act"] = replace(runtime.registry.tools["browser_act"], prepare=act)
    monkeypatch.setattr(runtime.browser, "open_url", open_url)
    monkeypatch.setattr(runtime.browser, "current_url", lambda thread_id: page["url"] or None)
    monkeypatch.setattr(runtime.browser, "read_text", read_text)
    monkeypatch.setattr(runtime.browsers, "end_of_run", end_of_run)


async def test_a_share_publishes_the_stored_words_and_proves_them(monkeypatch: pytest.MonkeyPatch) -> None:
    config: AppConfig = _config()
    login_env: dict[str, str] = await read_login_env(config.shell.login_env_timeout_s, ())
    opened: list[str] = []
    page: dict[str, str] = {"url": ""}
    with scratch_home() as home, eval_environment(home, {}):
        runtime: Runtime = await open_runtime(config, login_env)
        try:
            await runtime.router.register(_PROVIDER, ScriptedProvider(_PROVIDER, _turns()))
            pressed: list[str] = []
            _stand_in_browser(runtime, monkeypatch, page, opened, pressed)
            # A share run is offered its own tools and the browser's reading ones, nothing that types or runs.
            offered: set[str] = {tool.spec.name for tool in tools_for_mode(runtime.registry, "share")}
            assert {SHARE_COMPOSE_TOOL, SHARE_CLICK_TOOL, POST_SHARED_TOOL, "browser_snapshot"} <= offered
            assert offered.isdisjoint({"browser_act", "browser_open", "browser_eval", "shell", "write_file", "finish"})
            assert {name for name in offered if not name.startswith("browser_")} == {
                SHARE_COMPOSE_TOOL, SHARE_CLICK_TOOL, POST_SHARED_TOOL,
            }  # fmt: skip

            manager: RunManager = RunManager(runtime)
            shares: PostShares = PostShares(runtime, manager)
            await shares.start()
            context: ServerContext = ServerContext(
                runtime=runtime, manager=manager, scheduler=None, token=TOKEN, host="127.0.0.1", port=8765,
                started_at=time.time(), stopping=asyncio.Event(), post_shares=shares,
            )  # fmt: skip
            headers: dict[str, str] = {"Authorization": f"Bearer {TOKEN}"}
            app: ASGIApp = create_app(context)
            transport: httpx.ASGITransport = httpx.ASGITransport(app=app)
            try:
                async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1:8765") as http:
                    drafted: RunRecord = await manager.start(
                        "Draft two posts for my X", "task", SCRIPTED_MODEL, None, EVAL_SOURCE, None, None, "standard",
                        None, "yolo", False, (),
                    )  # fmt: skip
                    drafted = await _until_ended(runtime, drafted.id)
                    assert drafted.status == "done", drafted.result
                    events: list[EventRecord] = await runtime.store.list_events(drafted.id, 0, 500)
                    refused: list[EventRecord] = [
                        event
                        for event in events
                        if event.kind == "tool_result" and event.data.get("tool") == POST_SHARED_TOOL
                    ]
                    assert refused and refused[0].data.get("ok") is False
                    cards: EventRecord = next(event for event in events if event.kind == CARDS_EVENT)
                    # The chat is a bot's own whose tools hold no share tool, as the Social Media bot's daily drafts:
                    # its card's share still posts.
                    bot: AgentRecord = await runtime.store.create_agent(
                        "Social", "drafts posts", "", SCRIPTED_MODEL, None, None, ("web_search", "show_cards"), None,
                        None,
                    )  # fmt: skip
                    await runtime.store.bind_thread_agent(drafted.thread_id, bot.id)

                    def press(index: int) -> dict[str, Any]:
                        return {"run_id": drafted.id, "event_id": cards.id, "card_index": index, "action": "share"}

                    # The account Dot posts with is chosen on the Mac: a phone's yes to "Post as @…?" is refused.
                    async def by_phone(scope: Scope, receive: Receive, send: Send) -> None:
                        await app(
                            {**scope, "state": {**scope.get("state", {}), PHONE_STATE: "phone_test"}}, receive, send
                        )

                    phone: httpx.AsyncClient = httpx.AsyncClient(
                        transport=httpx.ASGITransport(app=by_phone), base_url="http://127.0.0.1:8765"
                    )
                    async with phone:
                        chosen: httpx.Response = await phone.post(
                            "/api/post-shares", json={**press(0), "handle": "owner"}, headers=headers
                        )
                    assert chosen.status_code == 403, chosen.text
                    assert await runtime.store.post_share_of_card(cards.id, 0) is None
                    other: httpx.Response = await http.post("/api/post-shares", json=press(2), headers=headers)
                    assert other.status_code == 422, other.text
                    first: httpx.Response = await http.post("/api/post-shares", json=press(0), headers=headers)
                    assert first.status_code == 200, first.text
                    again: httpx.Response = await http.post("/api/post-shares", json=press(0), headers=headers)
                    assert again.status_code == 409, again.text
                    second: httpx.Response = await http.post("/api/post-shares", json=press(1), headers=headers)
                    assert second.status_code == 200, second.text
                    queued: PostShareRecord = PostShareRecord.model_validate(second.json())
                    assert queued.state == "queued"
                    assert queued.due_at >= PostShareRecord.model_validate(first.json()).due_at + 30 * 60 - 1

                    share_id: str = first.json()["id"]
                    deadline: float = time.monotonic() + _WAIT_S
                    while (await runtime.store.get_post_share(share_id)).state in ("queued", "sharing"):
                        assert time.monotonic() < deadline, "the share did not settle"
                        await asyncio.sleep(0.1)
                    shared: PostShareRecord = await runtime.store.get_post_share(share_id)
                    assert (shared.state, shared.url) == ("shared", POST_URL), shared
                    assert shared.share_run_id is not None
                    share_run: RunRecord = await _until_ended(runtime, shared.share_run_id)
                    assert (share_run.mode, share_run.source, share_run.status) == ("share", "share", "done")
                    assert share_run.approvals == "yolo"
                    # The words went in X's compose address, as stored; the model wrote none of them.
                    assert opened[0].startswith("https://x.com/intent/post?text=Dot%20shares%20post%20cards%20now.")
                    assert opened[-1] == POST_URL
                    assert len(pressed) == 1, pressed
                    clicks: list[EventRecord] = [
                        event
                        for event in await runtime.store.list_events(share_run.id, 0, 500)
                        if event.kind == "tool_result" and event.data.get("tool") == SHARE_CLICK_TOOL
                    ]
                    assert [event.data.get("ok") for event in clicks] == [True, False], clicks

                    cancelled: httpx.Response = await http.post(f"/api/post-shares/{queued.id}/cancel", headers=headers)
                    assert cancelled.status_code == 200, cancelled.text
                    assert await runtime.store.post_share_of_card(cards.id, 1) is None
                    told: list[dict[str, Any]] = await _settled(runtime, drafted.id)
                    # Each card in its own order (the first may begin before the second is pressed).
                    assert [one["status"] for one in told if one["card_index"] == 0] == [
                        "queued",
                        "sharing",
                        "published",
                    ]
                    assert [one["status"] for one in told if one["card_index"] == 1] == ["queued", "draft"]
                    posted: dict[str, Any] = next(one for one in told if one["status"] == "published")
                    assert (posted["url"], posted["text"], posted["share_id"]) == (POST_URL, TEXT, share_id)
            finally:
                await shares.close()
                await manager.shutdown()
        finally:
            await close_runtime(runtime)


async def test_a_post_the_owner_said_no_to_leaves_the_share_failed_and_to_try_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Item 2356's review: a click the owner refused never ran, so it is no click that may have posted. The share is
    ``failed``, not ``unknown``, and Try again queues it."""
    base: AppConfig = _config()
    config: AppConfig = base.model_copy(update={"policy": base.policy.model_copy(update={"approvals": "ask"})})
    login_env: dict[str, str] = await read_login_env(config.shell.login_env_timeout_s, ())
    turns: list[ScriptedTurn] = [
        ScriptedTurn(text="", calls=(ScriptedCall(tool=SHOW_CARDS_TOOL, arguments={"cards": [_post(TEXT, "owner")]}),)),
        ScriptedTurn(
            text="", calls=(ScriptedCall(tool=FINISH_TOOL, arguments={"answer": "Drafted.", "success": True}),)
        ),
        ScriptedTurn(text="", calls=(ScriptedCall(tool=SHARE_COMPOSE_TOOL, arguments={}),)),
        ScriptedTurn(text="", calls=(ScriptedCall(tool=SHARE_CLICK_TOOL, arguments={"ref": "e1"}),)),
        ScriptedTurn(text="The owner said no to Post, so nothing was posted.", calls=()),
    ]
    opened: list[str] = []
    pressed: list[str] = []
    page: dict[str, str] = {"url": ""}
    with scratch_home() as home, eval_environment(home, {}):
        runtime: Runtime = await open_runtime(config, login_env)
        try:
            await runtime.router.register(_PROVIDER, ScriptedProvider(_PROVIDER, turns))
            _stand_in_browser(runtime, monkeypatch, page, opened, pressed)

            async def owner() -> None:
                """The owner: yes to each question, no to Post."""
                while True:
                    for asked in await runtime.store.list_approvals("pending", 20):
                        await runtime.approvals.resolve(asked.id, asked.tool != "browser_act", "user", "", None)
                    await asyncio.sleep(0.05)

            answering: asyncio.Task[None] = asyncio.create_task(owner())
            manager: RunManager = RunManager(runtime)
            shares: PostShares = PostShares(runtime, manager)
            await shares.start()
            try:
                drafted: RunRecord = await manager.start(
                    "Draft a post for my X", "task", SCRIPTED_MODEL, None, EVAL_SOURCE, None, None, "standard", None,
                    "yolo", False, (),
                )  # fmt: skip
                drafted = await _until_ended(runtime, drafted.id)
                assert drafted.status == "done", drafted.result
                cards: EventRecord = next(
                    event for event in await runtime.store.list_events(drafted.id, 0, 500) if event.kind == CARDS_EVENT
                )
                pressed_share: PostShareRecord = await shares.share(drafted.id, cards.id, 0, None)
                deadline: float = time.monotonic() + _WAIT_S
                while (await runtime.store.get_post_share(pressed_share.id)).state in ("queued", "sharing"):
                    assert time.monotonic() < deadline, "the share did not settle"
                    await asyncio.sleep(0.1)
                settled: PostShareRecord = await runtime.store.get_post_share(pressed_share.id)
                assert settled.share_run_id is not None
                clicks: list[EventRecord] = [
                    event
                    for event in await runtime.store.list_events(settled.share_run_id, 0, 500)
                    if event.kind == "tool_result" and event.data.get("tool") == SHARE_CLICK_TOOL
                ]
                assert [(event.data.get("flags"), event.data.get("ran")) for event in clicks] == [
                    (["public_post"], False)
                ], clicks
                assert pressed == []
                assert settled.state == "failed", settled
                assert settled.error is not None and settled.error.startswith("The share did not post it"), settled
                again: PostShareRecord = await shares.retry(settled.id)
                assert again.state == "queued"
            finally:
                answering.cancel()
                await shares.close()
                await manager.shutdown()
        finally:
            await close_runtime(runtime)
