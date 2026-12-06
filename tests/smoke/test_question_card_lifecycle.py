"""A question card's whole life (item 2683), on the pages of a daemon in Chrome. A run that asks while it works, and
goes on, leaves its choice card in the conversation; asked the same question again, the old card folds to "Replaced"; a
card the run closes itself folds to "No longer needed" and the run's reason; and the open one, answered by a message
written in the chat instead of a tap while the run still works, folds to "Answered in the chat". In
English at 1440 x 900 and in Turkish at a phone's 390 x 844, dark. Two tests use the daemon's API alone (item 2697): a
typed answer left in the queue closes nothing until it reaches a run, and a code review's own run does not close the
open card with its diff.

No network and no model service is used: the scripted model plays the runs of a daemon served by a real server.
"""

import asyncio
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
import pytest
import pytest_asyncio
from playwright.async_api import Browser, Locator, Page, async_playwright, expect

from dotagent.agent.manager import RunManager
from dotagent.agent.question_cards import AGENT_DECIDER, CHAT_DECIDER, REPLACED_DECIDER
from dotagent.config import load_default_config
from dotagent.core.types import JsonObject
from dotagent.evals.runner import SCRIPTED_MODEL, eval_config, eval_environment, scratch_home
from dotagent.evals.scripted import ScriptedProvider
from dotagent.evals.types import ScriptedCall, ScriptedTurn
from dotagent.llm.router import parse_model_ref
from dotagent.llm.types import ChatRequest, DeltaSink, ModelReply
from dotagent.runtime import Runtime, close_runtime, open_runtime
from dotagent.server import REVIEW_SOURCE
from dotagent.server.app import create_app
from dotagent.server.context import ServerContext
from dotagent.server.daemon import DotServer, bind_listener, serving_config
from dotagent.server.links import ui_url
from dotagent.store.models import ApprovalRecord, RunRecord
from dotagent.tools.meta import ASK_USER_TOOL, CLOSE_QUESTION_TOOL, FINISH_TOOL
from dotagent.tools.shell import read_login_env

pytestmark = pytest.mark.asyncio(loop_scope="module")

TOKEN: str = "question-card-lifecycle-test-token"
WAIT_S: float = 30.0
COLOUR: str = "Which colour should the buttons be?"
COLOURS: list[JsonObject] = [
    {"label": "Blue", "description": "The colour of the rest of the site.", "recommended": True},
    {"label": "Green", "description": "Stands out more, and matches the logo."},
]
SIZE: str = "Which size should they be?"
SIZES: list[JsonObject] = [{"label": "Small"}, {"label": "Large"}]
REASON: str = "The design file says large"
TYPED: str = "Make them green, and a little rounder"
_PROVIDER: str = parse_model_ref(SCRIPTED_MODEL).provider


def _call(tool: str, arguments: JsonObject) -> ScriptedTurn:
    return ScriptedTurn(text="", calls=(ScriptedCall(tool=tool, arguments=arguments),))


def _asking(question: str, options: list[JsonObject]) -> ScriptedTurn:
    return _call(ASK_USER_TOOL, {"question": question, "options": options, "wait": False})


# The run that asks: the colour, the colour again in other spacing, the size, which it then closes itself; then a step
# held until the owner has written their answer (:class:`_HeldProvider`), and its end, twice over: the run reads the
# written answer before it ends, or the chat's next run starts with it.
_ONE_CHAT: list[ScriptedTurn] = [
    _asking(COLOUR, COLOURS),
    _asking("which colour should  the buttons be", COLOURS),
    _asking(SIZE, SIZES),
    _call(CLOSE_QUESTION_TOOL, {"question": SIZE, "reason": REASON}),
    _call(FINISH_TOOL, {"answer": "Green it is.", "success": True}),
    _call(FINISH_TOOL, {"answer": "Green it is.", "success": True}),
]
_HELD_TURN: int = 4


class _HeldProvider(ScriptedProvider):
    """The script, whose turn :data:`_HELD_TURN` waits for ``release``: the run is at work while the owner writes."""

    def __init__(self, name: str, turns: list[ScriptedTurn], release: asyncio.Event) -> None:
        super().__init__(name, turns)
        self._release: asyncio.Event = release
        self._calls: int = 0

    async def complete(self, request: ChatRequest, sink: DeltaSink) -> ModelReply:
        self._calls += 1
        if self._calls == _HELD_TURN + 1:
            await self._release.wait()
        return await super().complete(request, sink)


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def login_env() -> dict[str, str]:
    return await read_login_env(load_default_config().shell.login_env_timeout_s, ())


@asynccontextmanager
async def _daemon(login_env: dict[str, str], release: asyncio.Event) -> AsyncIterator[tuple[Runtime, RunManager, str]]:
    """The daemon in the home of the environment, whose model plays :data:`_ONE_CHAT`, its held turn waiting for
    ``release``, served at the address it yields."""
    runtime: Runtime = await open_runtime(eval_config(load_default_config()), login_env)
    try:
        await runtime.router.register(_PROVIDER, _HeldProvider(_PROVIDER, _ONE_CHAT, release))
        manager: RunManager = RunManager(runtime)
        stopping: asyncio.Event = asyncio.Event()
        listener = bind_listener("127.0.0.1", 0)
        port: int = listener.getsockname()[1]
        context: ServerContext = ServerContext(
            runtime=runtime,
            manager=manager,
            scheduler=None,
            token=TOKEN,
            host="127.0.0.1",
            port=port,
            started_at=time.time(),
            stopping=stopping,
        )
        server: DotServer = DotServer(serving_config(create_app(context)), stopping)
        serving: asyncio.Task[None] = asyncio.create_task(server.serve(sockets=[listener]))
        while not server.started:
            assert not serving.done(), "the server stopped while starting"
            await asyncio.sleep(0.05)
        try:
            yield runtime, manager, f"http://127.0.0.1:{port}"
        finally:
            server.should_exit = True
            stopping.set()
            await serving
            await manager.shutdown()
    finally:
        await close_runtime(runtime)


async def _cards(runtime: Runtime, run: RunRecord) -> list[ApprovalRecord]:
    """The question cards ``run`` left, oldest first, whatever became of them."""
    cards: list[ApprovalRecord] = [
        record
        for status in ("left", "approved", "expired")
        for record in await runtime.store.list_approvals(status, 50)
        if record.run_id == run.id
    ]
    return sorted(cards, key=lambda card: card.created_at)


async def _asked(runtime: Runtime, run: RunRecord) -> list[ApprovalRecord]:
    """The run's three cards once the colour was asked again and the size closed: replaced, open, closed."""
    deadline: float = time.monotonic() + WAIT_S
    while len(cards := await _cards(runtime, run)) < 3 or cards[2].status == "left":
        assert time.monotonic() < deadline, f"the run left {cards}"
        await asyncio.sleep(0.05)
    return cards


@asynccontextmanager
async def _api(address: str) -> AsyncIterator[httpx.AsyncClient]:
    async with httpx.AsyncClient(
        base_url=address, headers={"Authorization": f"Bearer {TOKEN}"}, timeout=WAIT_S
    ) as client:
        yield client


@pytest.mark.browser
@pytest.mark.parametrize(("width", "height", "language"), [(1440, 900, "en"), (390, 844, "tr")])
async def test_a_card_is_replaced_closed_and_answered_in_the_chat(
    login_env: dict[str, str], tmp_path: Path, width: int, height: int, language: str
) -> None:
    """Item 2683: the card asked again folds to "Replaced", the one the run closed to its reason, and the open one,
    answered by a message written in the chat, to "Answered in the chat"; the store keeps who ended each and why."""
    words: dict[str, str] = (
        {
            "replaced": "Replaced by the same question below",
            "closed": f"No longer needed: {REASON}",
            "answered": "Answered in the chat",
        }
        if language == "en"
        else {
            "replaced": "Yerine yenisi soruldu",
            "closed": f"Artık gerekmiyor: {REASON}",
            "answered": "Sohbette yanıtlandı",
        }
    )
    release: asyncio.Event = asyncio.Event()
    with scratch_home() as home, eval_environment(home, {}):
        async with _daemon(login_env, release) as (runtime, manager, address), async_playwright() as playwright:
            host, port = "127.0.0.1", int(address.rpartition(":")[2])
            run: RunRecord = await manager.start(
                "Colour the buttons",
                "task",
                SCRIPTED_MODEL,
                None,
                "test",
                None,
                None,
                "standard",
                None,
                "ask",
                False,
                (),
            )
            deadline: float = time.monotonic() + WAIT_S
            while len(cards := await _cards(runtime, run)) < 3 or cards[2].status == "left":
                assert time.monotonic() < deadline, f"the run left {cards}"
                await asyncio.sleep(0.05)
            first, second, size = cards
            assert (first.status, first.decided_by) == ("expired", REPLACED_DECIDER)
            assert (second.status, second.decided_by) == ("left", None)
            assert (size.status, size.decided_by, size.note) == ("expired", AGENT_DECIDER, REASON)

            browser: Browser = await playwright.chromium.launch(channel=runtime.config.browser.channel, headless=True)
            try:
                page: Page = await browser.new_page(
                    viewport={"width": width, "height": height}, color_scheme="dark", reduced_motion="reduce"
                )
                await page.goto(ui_url(host, port, TOKEN))
                await page.evaluate(f"localStorage.setItem('dot.uiLanguage', '{language}')")
                await page.goto(f"{address}/#/runs/{run.id}")
                await page.reload()
                shown: Locator = page.locator(".choice-card")
                await expect(shown).to_have_count(3)
                await expect(shown.nth(0)).to_have_attribute("data-state", "replaced")
                await expect(shown.nth(0).locator(".choice-card-chosen")).to_have_text(words["replaced"])
                await expect(shown.nth(1).locator(".choice-card-option")).to_have_count(2)
                await expect(shown.nth(2)).to_have_attribute("data-state", "closed")
                await expect(shown.nth(2).locator(".choice-card-chosen")).to_have_text(words["closed"])
                await shown.nth(1).scroll_into_view_if_needed()
                await page.screenshot(path=str(tmp_path / f"cards-{width}-{language}.png"))

                # Written in the chat while the run works, instead of a tap. ⌘⇧Enter sends it into the run at work: one
                # left in the queue answers its card only when it is delivered to a run (item 2697), and this page holds
                # the run at its last step.
                box: Locator = page.locator(".dock .composer textarea").last
                await box.fill(TYPED)
                await box.press("ControlOrMeta+Shift+Enter")
                await expect(shown.nth(1)).to_have_attribute("data-state", "answered")
                await expect(shown.nth(1).locator(".choice-card-chosen")).to_have_text(words["answered"])
                await expect(shown.nth(1).locator(".choice-card-option")).to_have_count(0)
                answered: ApprovalRecord = await runtime.store.get_approval(second.id)
                assert (answered.status, answered.decided_by, answered.note) == ("approved", CHAT_DECIDER, TYPED)
                # Nothing of the chat waits on the owner any more: its row stops saying "Needs you".
                assert await runtime.store.count_left_in_chat(run.thread_id) == 0
                await shown.nth(1).scroll_into_view_if_needed()
                await page.screenshot(path=str(tmp_path / f"answered-{width}-{language}.png"))
            finally:
                release.set()
                await browser.close()
            async with asyncio.timeout(WAIT_S):
                assert (await manager.wait(run.id)).status == "done"


async def test_a_typed_answer_in_the_queue_closes_its_card_only_when_it_reaches_a_run(
    login_env: dict[str, str],
) -> None:
    """Item 2697: a message typed while the run works waits in the queue and closes nothing; deleted there, it leaves
    the card open, and the next message closes it as answered in the chat when it starts the chat's next run."""
    release: asyncio.Event = asyncio.Event()
    with scratch_home() as home, eval_environment(home, {}):
        async with _daemon(login_env, release) as (runtime, manager, address), _api(address) as client:
            try:
                run: RunRecord = await manager.start(
                    "Colour the buttons",
                    "task",
                    SCRIPTED_MODEL,
                    None,
                    "test",
                    None,
                    None,
                    "standard",
                    None,
                    "ask",
                    False,
                    (),
                )
                cards: list[ApprovalRecord] = await _asked(runtime, run)
                open_card: ApprovalRecord = cards[1]
                # Written while the run works: it waits in the queue, and the card stays open.
                first: httpx.Response = await client.post(
                    f"/api/threads/{run.thread_id}/queue", json={"text": TYPED, "model": SCRIPTED_MODEL}
                )
                assert first.status_code == 201, first.text
                waiting = first.json()["messages"]
                assert [message["text"] for message in waiting] == [TYPED]
                assert (await runtime.store.get_approval(open_card.id)).status == "left"
                # Deleted before any run read it: still open, so pressing it is not refused with 409.
                removed: httpx.Response = await client.delete(f"/api/queue/{waiting[0]['id']}")
                assert removed.status_code == 200, removed.text
                assert (await runtime.store.get_approval(open_card.id)).status == "left"
                # The next message waits too, and closes the card when the run ends and it starts the next one.
                second: httpx.Response = await client.post(
                    f"/api/threads/{run.thread_id}/queue", json={"text": TYPED, "model": SCRIPTED_MODEL}
                )
                assert second.status_code == 201, second.text
                assert (await runtime.store.get_approval(open_card.id)).status == "left"
                release.set()
                deadline: float = time.monotonic() + WAIT_S
                while (await runtime.store.get_approval(open_card.id)).status == "left":
                    assert time.monotonic() < deadline, "the card did not close when the message was delivered"
                    await asyncio.sleep(0.05)
                answered: ApprovalRecord = await runtime.store.get_approval(open_card.id)
                assert (answered.status, answered.decided_by, answered.note) == ("approved", CHAT_DECIDER, TYPED)
                assert (await manager.wait(run.id)).status == "done"
            finally:
                release.set()


async def test_a_code_reviews_run_does_not_close_an_open_question_with_its_diff(
    login_env: dict[str, str],
) -> None:
    """Item 2697: ``dotx run --review --thread`` starts a run of the source ``review`` in a chat whose mid-run question
    still waits; the diff is no answer a person typed, and the card stays open."""
    release: asyncio.Event = asyncio.Event()
    with scratch_home() as home, eval_environment(home, {}):
        async with _daemon(login_env, release) as (runtime, manager, address), _api(address) as client:
            try:
                run: RunRecord = await manager.start(
                    "Colour the buttons",
                    "task",
                    SCRIPTED_MODEL,
                    None,
                    "test",
                    None,
                    None,
                    "standard",
                    None,
                    "ask",
                    False,
                    (),
                )
                cards: list[ApprovalRecord] = await _asked(runtime, run)
                open_card: ApprovalRecord = cards[1]
                release.set()
                assert (await manager.wait(run.id)).status == "done"
                review: httpx.Response = await client.post(
                    "/api/runs",
                    json={
                        "goal": "Review the change: the diff",
                        "thread_id": run.thread_id,
                        "model": SCRIPTED_MODEL,
                        "approvals": "ask",
                        "source": REVIEW_SOURCE,
                    },
                )
                assert review.status_code == 201, review.text
                reviewed: RunRecord = await manager.wait(review.json()["id"])
                assert reviewed.source == REVIEW_SOURCE
                assert (await runtime.store.get_approval(open_card.id)).status == "left"
            finally:
                release.set()
