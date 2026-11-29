"""How long a chat keeps its current tab once its run has ended (items 696, 1168 and 2152): no time at all by default,
whoever ran in it, so every tab the run used closes; ``tab_idle_s`` when the run ended needing something of the owner,
whose answer goes on from that tab; ``keep_tabs_after_run_s`` when the owner asked to look at what a run left; never for
a helper's chat."""

from dotagent.agent.manager import tab_kept_after_run_s
from dotagent.config import BrowserConfig, load_default_config
from dotagent.proactive import INITIATIVE_SOURCE
from dotagent.scheduler import SCHEDULE_SOURCE
from dotagent.store.models import RunRecord

_OWNERS: str = "web"
_BROWSER: BrowserConfig = load_default_config().browser
_LOOKING: BrowserConfig = _BROWSER.model_copy(update={"keep_tabs_after_run_s": 120.0})


def _run(parent_run_id: str | None, source: str) -> RunRecord:
    return RunRecord(
        id="run_one",
        thread_id="thread_one",
        goal="Check the page",
        mode="task",
        model="ollama:scripted",
        status="done",
        created_at=1.0,
        finished_at=2.0,
        result="Done.",
        steps=2,
        input_tokens=0,
        output_tokens=0,
        parent_run_id=parent_run_id,
        source=source,
        effort=None,
        speed="standard",
        once=None,
        approvals="yolo",
        goal_mode=False,
        campaign_id=None,
        agent_id=None,
        rewindable=False,
    )


def test_a_run_that_needs_nothing_closes_every_tab_of_its_chat_by_default() -> None:
    assert _BROWSER.keep_tabs_after_run_s == 0
    assert tab_kept_after_run_s(_run(None, _OWNERS), "", _BROWSER) == 0
    assert tab_kept_after_run_s(_run(None, SCHEDULE_SOURCE), "", _BROWSER) == 0
    assert tab_kept_after_run_s(_run(None, INITIATIVE_SOURCE), " ", _BROWSER) == 0


def test_a_run_that_waits_on_the_owner_keeps_its_tab_until_tab_idle_s() -> None:
    needs: str = "Your one-time code for the bank"
    assert tab_kept_after_run_s(_run(None, SCHEDULE_SOURCE), needs, _BROWSER) == _BROWSER.tab_idle_s
    assert tab_kept_after_run_s(_run(None, _OWNERS), needs, _LOOKING) == _BROWSER.tab_idle_s


def test_the_owner_may_keep_a_runs_tab_to_look_at_it_but_never_a_helpers() -> None:
    assert tab_kept_after_run_s(_run(None, _OWNERS), "", _LOOKING) == 120.0
    assert tab_kept_after_run_s(_run(None, SCHEDULE_SOURCE), "", _LOOKING) == 120.0
    assert tab_kept_after_run_s(_run("run_parent", "delegate"), "", _LOOKING) == 0
    assert tab_kept_after_run_s(_run("run_parent", "delegate"), "Sign in to the shop", _LOOKING) == 0
