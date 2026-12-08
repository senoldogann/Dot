"""The pages a turn read on the web stay out from under its answer (item 2665), in a real Chrome and WebKit on a daemon
of its own: the scripted model fetches two pages of a site on this Mac and answers, and nothing reaches the network.

Dot Next draws an answer with its links in the words and its fetches in the work log, and draws no sources row. The
same holds here.

- **No row under the answer**, on the run's own page and as an earlier turn.
- **The fetches stay in the work log**: opening the finished run's line shows "Opened 2 pages", and an earlier turn
  keeps that same line in its steps.
- **An answer that read nothing has no row**, and the conversation is no wider than a phone.
"""

from collections.abc import Iterator

import pytest
import pytest_asyncio
import test_chat_calm
from playwright.async_api import Browser, Locator, async_playwright, expect
from test_chat_calm import _OWNERS_PHONE, TOKEN, _daemon, _done

from dotagent.config import AppConfig, load_default_config
from dotagent.evals.runner import SCRIPTED_MODEL, eval_environment, scratch_home, site_config
from dotagent.evals.site import serve_site
from dotagent.evals.types import ScriptedCall, ScriptedTurn, SitePage
from dotagent.server.links import ui_url
from dotagent.store.models import RunRecord
from dotagent.tools.shell import read_login_env

pytestmark = [pytest.mark.browser, pytest.mark.asyncio(loop_scope="module")]

_PAGES: tuple[SitePage, ...] = (
    SitePage(
        path="/cloud",
        status=200,
        body="<html><head><title>Cloud servers and pricing</title></head><body><p>CX22: 4.51</p></body></html>",
        location=None,
    ),
    SitePage(
        path="/pricing",
        status=200,
        body="<html><head><title>Pricing of the platform</title></head><body><p>shared: 5.70</p></body></html>",
        location=None,
    ),
)
_ANSWER: str = "Hetzner is cheaper for a small app: 4.51 a month against 5.70."
_FOLLOW: str = "Then write the deploy script."


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def login_env() -> dict[str, str]:
    return await read_login_env(load_default_config().shell.login_env_timeout_s, ())


@pytest.fixture
def site(monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    """The pages, served on this Mac, and the daemon's web tools allowed to reach them."""
    defaults: AppConfig = site_config(load_default_config())
    monkeypatch.setattr(test_chat_calm, "load_default_config", lambda: defaults)
    with serve_site(_PAGES) as address:
        yield address.replace("127.0.0.1", "localhost")


def _turns(site: str) -> list[ScriptedTurn]:
    fetch = [ScriptedCall(tool="web_fetch", arguments={"url": f"{site}{page.path}"}) for page in _PAGES]
    return [
        ScriptedTurn(text="", calls=tuple(fetch)),
        ScriptedTurn(text=_ANSWER, calls=()),
        ScriptedTurn(text="Done: deploy.sh is written.", calls=()),
    ]


async def _chat(manager: test_chat_calm.RunManager, goal: str, thread: str | None) -> RunRecord:
    return await manager.start(
        goal, "chat", SCRIPTED_MODEL, thread, "test", None, None, "standard", None, "yolo", False, ()
    )


async def _no_sources_row(answer: Locator) -> None:
    """Nothing is listed under `answer`: no sources row between its words and its foot."""
    await expect(answer).to_contain_text(_ANSWER)
    await expect(answer.locator(":scope > .answer-sources")).to_have_count(0)


async def _fetches_in_the_log(scope: Locator) -> None:
    """The two pages the turn read are in its work log, grouped as the phone groups a web step."""
    text: str | None = await scope.locator(".step-run").first.text_content()
    assert text is not None and "Opened 2 pages" in text, text


async def test_an_answer_keeps_the_pages_its_turn_read_in_the_work_log(login_env: dict[str, str], site: str) -> None:
    with scratch_home() as home, eval_environment(home, {}):
        async with _daemon(login_env, _turns(site)) as (runtime, manager, address), async_playwright() as playwright:
            first: RunRecord = await _done(runtime, await _chat(manager, "Hetzner or Fly.io?", None))
            second: RunRecord = await _done(runtime, await _chat(manager, _FOLLOW, first.thread_id))
            host, port = "127.0.0.1", int(address.rpartition(":")[2])
            chromium: Browser = await playwright.chromium.launch(channel=runtime.config.browser.channel, headless=True)
            webkit: Browser = await playwright.webkit.launch(headless=True)
            try:
                for phone in (False, True):
                    options = (
                        {**playwright.devices[_OWNERS_PHONE], "color_scheme": "light", "reduced_motion": "reduce"}
                        if phone
                        else {"viewport": {"width": 1280, "height": 900}, "reduced_motion": "reduce"}
                    )
                    context = await (webkit if phone else chromium).new_context(**options)
                    page = await context.new_page()
                    # The line that opens the log is "Worked for …", which stands only with Show working time on.
                    await page.add_init_script("localStorage.setItem('dot.workTime', 'shown')")
                    errors: list[str] = []
                    page.on("pageerror", lambda error, seen=errors: seen.append(str(error)))
                    await page.goto(ui_url(host, port, TOKEN))
                    # The run's own page: no row under the answer, and the fetches in the work log once its line opens.
                    await page.goto(f"{address}/#/runs/{first.id}")
                    await _no_sources_row(page.locator("article.answer").last)
                    line: Locator = page.locator(".run-thread > .work-status")
                    await expect(line).to_be_visible()
                    await line.click()
                    await _fetches_in_the_log(page.locator(".run-thread"))
                    # The later message's page: the first turn, drawn from its stored events, is the same, and the
                    # answer that read nothing has no row.
                    await page.goto(f"{address}/#/runs/{second.id}")
                    answers: Locator = page.locator("article.answer")
                    await expect(answers).to_have_count(2)
                    await expect(answers.last).to_contain_text("deploy.sh")
                    await answers.first.scroll_into_view_if_needed()
                    await _no_sources_row(answers.first)
                    turn: Locator = answers.first.locator("xpath=ancestor::section[contains(@class,'turn')]")
                    await _fetches_in_the_log(turn)
                    await expect(answers.last.locator(".answer-sources")).to_have_count(0)
                    assert not await page.evaluate("document.documentElement.scrollWidth > innerWidth")
                    assert errors == [], errors
                    await context.close()
            finally:
                await chromium.close()
                await webkit.close()
