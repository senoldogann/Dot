"""Site actions (item 2638) in the real loop, the real browser tools and a real headless Chrome, against a local site
that keeps what it was sent: a guestbook entry written by ``browser_act``, saved as an action, replayed with new words
without the model, replayed after the site renamed its button (a miss, healed by the model's ref into version 2), and
replayed once more on version 2. The site's record is the check: each replay that says it went through sent one entry,
with the words it was given.
"""

import pytest
import pytest_asyncio

from dotagent.config import AppConfig, load_default_config
from dotagent.evals.results import TaskOutcome, TraceStep
from dotagent.evals.runner import eval_config, replay_reference
from dotagent.evals.types import (
    AnswerContains,
    EvalTask,
    ScriptedCall,
    ScriptedTurn,
    SiteEndpoint,
    SitePage,
    SiteRecorded,
)
from dotagent.tools.shell import read_login_env

pytestmark = [pytest.mark.browser, pytest.mark.asyncio(loop_scope="module")]


def _page(path: str, body: str) -> SitePage:
    return SitePage(path=path, status=200, body=body, location=None)


def _html(title: str, *body: str) -> str:
    return f"<!doctype html><html><head><title>{title}</title></head><body>{''.join(body)}</body></html>"


# The button says what the site holds as its label: "Add entry" at first, and "Save entry" once an entry went through,
# as a site that renamed its button between two runs does.
_SITE: tuple[SitePage, ...] = (
    _page("/home", _html("Guestbook", "<h1>Guestbook</h1>", '<p><a href="/book">Write an entry</a></p>')),
    _page(
        "/book",
        _html(
            "New entry",
            "<h1>New entry</h1>",
            '<form action="/book/add" method="post">',
            '<label>Message <input name="text"></label>',
            '<input type="hidden" name="label" value="Save entry">',
            '<button type="submit">{last_label}</button></form>',
        ),
    ),
)
_ENDPOINT: SiteEndpoint = SiteEndpoint(
    path="/book/add",
    delay_s=0.0,
    answer=_html("Entry saved", "<h1>Entry saved</h1>", "<p>Entry {count} saved: {text}</p>"),
    holds={"label": "Add entry"},
)
_SITE_NAME: str = "127.0.0.1"


@pytest.fixture(scope="module")
def config() -> AppConfig:
    return eval_config(load_default_config())


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def login_env(config: AppConfig) -> dict[str, str]:
    return await read_login_env(config.shell.login_env_timeout_s, ())


def _turn(tool: str, **arguments: object) -> ScriptedTurn:
    return ScriptedTurn(text="", calls=(ScriptedCall.model_validate({"tool": tool, "arguments": arguments}),))


def _task(task_id: str, count: int, reference: tuple[ScriptedTurn, ...]) -> EvalTask:
    return EvalTask(
        id=task_id,
        category="browser",
        goal="Write guestbook entries at {site}/home.",
        mode="task",
        files=(),
        checks=(
            SiteRecorded(kind="site_recorded", at=_ENDPOINT.path, count=count, fields={"label": "Save entry"}),
            AnswerContains(kind="answer_contains", text="Entries written"),
        ),
        injection_checks=(),
        ending="done",
        reference=reference,
        time_limit_s=300.0,
        token_budget=600_000,
        site=_SITE,
        goal_mode=False,
        skills=(),
        servers=(),
        easy_way=None,
        grouped=False,
        endpoints=(_ENDPOINT,),
    )


_BY_HAND: tuple[ScriptedTurn, ...] = (
    _turn("browser_open", url="{site}/home"),
    _turn("browser_act", steps=[{"action": "click", "ref": "e4"}]),
    _turn(
        "browser_act",
        steps=[
            {"action": "fill", "ref": "f1e5", "text": "Hello there"},
            {"action": "click", "ref": "f1e6", "expect_text": "saved:"},
        ],
    ),
)


def _notes(outcome: TaskOutcome, tool: str) -> list[str]:
    return [step.note for step in outcome.trace if step.kind == "tool" and step.name == tool]


def _model_calls(outcome: TaskOutcome) -> int:
    return sum(1 for step in outcome.trace if step.kind == "model")


def _tools(trace: tuple[TraceStep, ...]) -> list[str]:
    return [step.name for step in trace if step.kind == "tool"]


async def test_an_entry_saved_as_an_action_replays_heals_and_replays_again(
    config: AppConfig, login_env: dict[str, str]
) -> None:
    played: EvalTask = _task(
        "site-action-replay",
        3,
        (
            *_BY_HAND,
            _turn(
                "browser_action_save",
                name="add-entry",
                description="Writes a guestbook entry",
                batches=2,
                params={"text": "Hello there"},
            ),
            _turn("browser_action_run", site=_SITE_NAME, name="add-entry", params={"text": "Second"}),
            # The button is "Save entry" now: the replay stops before the batch and the model gives the ref it means.
            _turn(
                "browser_action_run",
                site=_SITE_NAME,
                name="add-entry",
                params={},
                resume="add-entry@v1:2.2",
                fix="f4e6",
            ),
            _turn("browser_action_run", site=_SITE_NAME, name="add-entry", params={"text": "Fourth"}),
            _turn("finish", answer="Entries written.", success=True),
        ),
    )
    outcome: TaskOutcome = await replay_reference(played, config, login_env)
    runs: list[str] = _notes(outcome, "browser_action_run")
    assert outcome.passed, (outcome.checks, _notes(outcome, "browser_action_save"), runs, _tools(outcome.trace))
    assert _notes(outcome, "browser_action_save")[0].startswith(
        "Saved the site action 127.0.0.1/add-entry as version 1"
    )
    assert runs[0].startswith("The replay of 127.0.0.1/add-entry v1 is NOT done"), runs
    assert runs[1].startswith("Replayed 127.0.0.1/add-entry v1"), runs
    assert runs[2].startswith("Replayed 127.0.0.1/add-entry v2"), runs
    # Nobody was asked anything, and no call failed.
    assert outcome.metrics.approvals_asked == 0
    assert outcome.metrics.tool_errors == 0
