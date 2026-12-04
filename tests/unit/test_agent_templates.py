"""Ready-made agents (item 315): the gallery shows a template per card, and a card becomes an agent in one click, so
what every card needs is checked here where a click cannot reach it: an id handed out once, words that say what the
agent is for and what it needs of the Mac, and, for the Reviewer, the conventions this repository reviews by, because
an agent started from it should not have to be told them again."""

import ast
import re
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from dotagent.agent.templates import TEAMS, TEMPLATES, find_team, find_template
from dotagent.config import load_default_config
from dotagent.core.errors import NotFoundError
from dotagent.scheduler.timing import plan_cron
from dotagent.server.views import ScheduleCreateRequest
from dotagent.tools.groups import group_of

ROOT: Path = Path(__file__).resolve().parents[2]
# The tools of the scope's gate and the two scans a Hackerbot runs under.
SCOPE_TOOLS: frozenset[str] = frozenset({"recon", "security_scan", "scope_add", "scope_list", "scope_check"})
# The calls that make a tool, whose ``name`` is the name a model calls it by.
_BUILDERS: frozenset[str] = frozenset({"make_tool", "make_path_tool", "make_live_tool", "make_reviewed_tool", "_build"})


def _string_constants(tree: ast.Module) -> dict[str, str]:
    """The string constants a module gives a name to: ``NAME = "value"`` and ``NAME: str = "value"``."""
    found: dict[str, str] = {}
    for node in ast.walk(tree):
        if not isinstance(node, ast.Assign | ast.AnnAssign):
            continue
        value: ast.expr | None = node.value
        if not (isinstance(value, ast.Constant) and isinstance(value.value, str)):
            continue
        targets: list[ast.expr] = list(node.targets) if isinstance(node, ast.Assign) else [node.target]
        found.update({target.id: str(value.value) for target in targets if isinstance(target, ast.Name)})
    return found


def _built_tools() -> frozenset[str]:
    """Every tool name a builder under ``src/dotagent/tools`` makes, read from the source so that the check runs on a
    machine without PyObjC (the registry's build imports the desktop's tools): the ``name`` of each call, whether it is
    written there or named by a constant of its module or of another (``SKILL_TOOL``)."""
    sources: dict[Path, ast.Module] = {
        path: ast.parse(path.read_text(encoding="utf-8")) for path in (ROOT / "src" / "dotagent").rglob("*.py")
    }
    values: dict[str, set[str]] = {}
    for tree in sources.values():
        for name, value in _string_constants(tree).items():
            values.setdefault(name, set()).add(value)
    # A name that two modules give two values is no tool's name: it is left to the literal or to its own module.
    constants: dict[str, str] = {name: next(iter(held)) for name, held in values.items() if len(held) == 1}
    names: set[str] = set()
    for path, tree in sources.items():
        if path.parent.name != "tools":
            continue
        local: dict[str, str] = {**constants, **_string_constants(tree)}
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            called: str = node.func.id if isinstance(node.func, ast.Name) else ""
            if called not in _BUILDERS:
                continue
            for keyword in node.keywords:
                if keyword.arg != "name":
                    continue
                if isinstance(keyword.value, ast.Constant) and isinstance(keyword.value.value, str):
                    names.add(keyword.value.value)
                elif isinstance(keyword.value, ast.Name) and keyword.value.id in local:
                    names.add(local[keyword.value.id])
    return frozenset(names)


# The tools that reach the web: a Reviewer reads this Mac's code and the checks of what changed.
WEB: frozenset[str] = frozenset({"web_search", "web_fetch", "web_crawl", "web_extract"})


def test_every_template_is_found_under_an_id_of_its_own() -> None:
    ids: list[str] = [template.id for template in TEMPLATES]
    assert len(ids) == len(set(ids))
    for template in TEMPLATES:
        assert find_template(template.id) is template
        assert template.name
        assert template.role
        assert template.instructions
        assert template.needs


def test_the_hackerbot_carries_the_scope_protocol_and_the_failure_table() -> None:
    """A Hackerbot asks the gate first: the protocol is in its instructions step by step, and what to do when the gate
    says no is written down, so a run is not left inventing a way round it."""
    hackerbot = find_template("hackerbot")
    assert hackerbot.name == "Hackerbot"
    for said in (
        "SCOPE PROTOCOL",
        "FAILURE TABLE",
        "web_fetch",
        "source_url",
        "scope_add(",
        "scope_check(",
        "recon",
        "security_scan",
        "[recon] scope_platforms",
        "api.x.com",
        "429",
        "403",
        "toml",
    ):
        assert said in hackerbot.instructions, said
    # Its trade is the scope's, and a name no builder makes would be a tool its agent cannot call.
    assert set(hackerbot.tools) >= SCOPE_TOOLS
    assert all(group_of(tool) == "recon" for tool in SCOPE_TOOLS)
    assert set(hackerbot.tools) <= _built_tools(), sorted(set(hackerbot.tools) - _built_tools())
    assert "draft_message" in hackerbot.tools
    # It reads what a request reads: no browser and no shell.
    assert not {"browser_open", "shell", "terminal_open"} & set(hackerbot.tools)


def test_a_template_that_is_not_there_is_a_not_found() -> None:
    with pytest.raises(NotFoundError):
        find_template("no-such-template")


def test_the_reviewer_carries_the_review_conventions_of_this_repository() -> None:
    """An agent started from the Reviewer reviews the way REVIEW.md asks, and changes nothing but its report."""
    reviewer = find_template("reviewer")
    assert "shell" in reviewer.tools, "the reviewer runs git and the checks itself"
    assert not WEB & set(reviewer.tools), "the reviewer reads this Mac, not the web"
    for said in ("REVIEW.md", "file and line", "Important", "Nit", "Pre-existing", "reports/", "draft_message"):
        assert said in reviewer.instructions, said


def test_every_template_names_the_tools_its_agent_may_use() -> None:
    """Item 425: no template starts an agent with every tool, and every one drafts what it writes to a person."""
    assert all(template.tools for template in TEMPLATES), "a template left to every tool"
    assert all("draft_message" in template.tools for template in TEMPLATES), "every template drafts what it writes"


# The days a template's schedule names in words, as a cron expression's day of the week.
_DAYS: dict[str, str] = {"Weekdays": "1-5", "Every day": "*", "Mondays": "1", "Fridays": "5"}


def test_a_template_that_suggests_a_schedule_carries_the_one_its_card_says() -> None:
    """Item 464: the schedule a template suggests is a cron expression that fires when its card says, which the
    scheduler takes (no gap under its least), and the goal of each run, which a schedule's request holds; both are
    empty exactly when the card suggests none."""
    least_gap: int = load_default_config().scheduler.min_interval_s
    suggesting: list[str] = []
    for template in TEMPLATES:
        assert (template.cron == "") == (template.schedule == "") == (template.task == ""), template.id
        if template.schedule == "":
            continue
        suggesting.append(template.id)
        said: re.Match[str] | None = re.match(
            r"(Weekdays|Every day|Mondays|Fridays) at (\d{1,2}):(\d{2}): ", template.schedule
        )
        assert said is not None, template.schedule
        assert template.cron == f"{int(said.group(3))} {int(said.group(2))} * * {_DAYS[said.group(1)]}", template.id
        plan_cron(template.cron, ZoneInfo("Europe/Istanbul"), least_gap, 1_800_000_000.0)
        ScheduleCreateRequest(
            name=template.name, goal=template.task, cron=template.cron, agent_id="agt_x", enabled=False
        )
        assert template.task.endswith("."), template.id
    assert len(suggesting) == 11, suggesting


def test_every_team_is_made_of_templates_there_are_each_named_once() -> None:
    """Item 504: a team has an id of its own, is found under it, and names two templates of the gallery at least, each
    once, so its card shows each agent and its Use makes each one."""
    ids: list[str] = [team.id for team in TEAMS]
    assert len(set(ids)) == len(ids)
    known: set[str] = {template.id for template in TEMPLATES}
    for team in TEAMS:
        assert len(team.members) >= 2, team.id
        assert len(set(team.members)) == len(team.members), team.id
        assert set(team.members) <= known, team.id
        assert team.purpose != "", team.id
        assert find_team(team.id) == team


def test_a_team_that_is_not_there_is_a_not_found() -> None:
    with pytest.raises(NotFoundError):
        find_team("no-such-team")
