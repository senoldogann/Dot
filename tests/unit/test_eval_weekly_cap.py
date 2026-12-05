"""Saved eval spend counts only within the rolling week and can stop a live batch before its next attempt."""

import time
from pathlib import Path

import pytest

from dotagent import cli_eval
from dotagent.cli_commands import EvalRunCommand
from dotagent.config import load_config, load_default_config
from dotagent.core.errors import ConfigError
from dotagent.evals import runner
from dotagent.evals.catalog import all_tasks
from dotagent.evals.reports import load_report, save_report
from dotagent.evals.results import EvalReport, EvalSettings, EvalSpend, RunMetrics, TaskOutcome
from dotagent.evals.weekly import WeeklyBudget, WeeklyLimitReached, weekly_tokens
from dotagent.harness.components import NO_HARNESS

WEEK = 7 * 24 * 60 * 60


def _outcome(tokens: int, finished_at: float | None) -> TaskOutcome:
    task = all_tasks()[0]
    return TaskOutcome(
        task_id=task.id,
        category=task.category,
        attempt=1,
        passed=True,
        status="done",
        cut="none",
        answer="done",
        checks=(),
        metrics=RunMetrics(
            steps=1,
            input_tokens=tokens - 1,
            output_tokens=1,
            tool_calls=0,
            tool_errors=0,
            invalid_arguments=0,
            stalls=0,
            compactions=0,
            unanswered_questions=0,
        ),
        seconds=1,
        finished_at=finished_at,
    )


def _report(model: str, finished_at: float, outcomes: tuple[TaskOutcome, ...]) -> EvalReport:
    return EvalReport(
        model=model,
        started_at=finished_at - 10,
        finished_at=finished_at,
        settings=EvalSettings(effort="medium", goal_mode=False, context_tokens="most", preset="standard"),
        outcomes=outcomes,
    )


def test_the_ledger_counts_saved_tokens_by_model_provider_and_completion_time() -> None:
    now = float(WEEK * 2)
    reports = (
        _report("claude_code:opus", now, (_outcome(10, now - WEEK), _outcome(30, now - WEEK - 1))),
        _report("openrouter:one:tag", now, (_outcome(14, None),)).model_copy(
            update={"unscored": (EvalSpend(finished_at=now - 1, tokens=6),)}
        ),
        _report("openrouter:two", now - WEEK - 1, (_outcome(999, None),)),
        _report("openrouter:three", now, (_outcome(15, now - 1), _outcome(400, now + 1))),
    )
    assert weekly_tokens(reports, now) == {"claude_code": 10, "openrouter": 35}


@pytest.mark.asyncio
async def test_runner_does_not_start_an_attempt_at_the_cap(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    called = 0

    async def attempt(*args: object) -> TaskOutcome:
        nonlocal called
        called += 1
        return _outcome(10, time.time())

    monkeypatch.setattr(runner, "_attempt", attempt)
    config = load_default_config()
    model = "claude_code:opus"
    budget = WeeklyBudget(tmp_path, "claude_code", "claude_code", 10)
    outcomes = runner.play(config, {}, {}, model, (all_tasks()[0],), 2, NO_HARNESS, False, budget)
    first = await anext(outcomes)
    save_report(tmp_path / "run.json", _report(model, time.time(), (first,)))
    with pytest.raises(WeeklyLimitReached, match=r"claude_code.*10.*10.*eval.weekly_token_cap.claude_code"):
        await anext(outcomes)
    assert called == 1


def test_a_provider_cap_overrides_the_default_and_zero_is_valid(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    path.write_text("[eval.weekly_token_cap]\nopenrouter = 0\n", encoding="utf-8")
    config = load_config(path)
    caps = config.eval.weekly_token_cap
    assert caps == {"claude_code": 8_000_000, "default": 20_000_000, "openrouter": 0}
    budget = WeeklyBudget.for_model(tmp_path, "openrouter:test", caps)
    with pytest.raises(WeeklyLimitReached, match=r"openrouter.*0.*0.*eval.weekly_token_cap.openrouter"):
        budget.ensure_available(0)
    assert WeeklyBudget.for_model(tmp_path, "ollama:qwen:tag", caps).cap == 20_000_000

    path.write_text("[eval.weekly_token_cap]\nopenrouter = -1\n", encoding="utf-8")
    with pytest.raises(ConfigError, match=r"eval.weekly_token_cap.openrouter"):
        load_config(path)


@pytest.mark.asyncio
async def test_scripted_reference_attempts_do_not_use_the_live_cap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def attempt(*args: object) -> TaskOutcome:
        return _outcome(10, time.time())

    monkeypatch.setattr(runner, "_attempt", attempt)
    budget = WeeklyBudget(tmp_path, "ollama", "default", 0)
    outcomes = [
        outcome
        async for outcome in runner.play(
            load_default_config(), {}, {}, runner.SCRIPTED_MODEL, (all_tasks()[0],), 1, NO_HARNESS, True, budget
        )
    ]
    assert len(outcomes) == 1


@pytest.mark.asyncio
async def test_cli_prints_the_cap_and_keeps_tokens_spent_before_a_plan_cut(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    task = all_tasks()[0]

    async def attempt(*args: object) -> TaskOutcome:
        return _outcome(10, time.time()).model_copy(update={"cut": "plan_window", "passed": False})

    async def login(*args: object) -> dict[str, str]:
        return {}

    monkeypatch.setattr(cli_eval, "load_user_config", load_default_config)
    monkeypatch.setattr(cli_eval, "evals_dir", lambda: tmp_path)
    monkeypatch.setattr(cli_eval, "lookup_secrets", lambda *args: {})
    monkeypatch.setattr(cli_eval, "required_secret_names", lambda *args: [])
    monkeypatch.setattr(cli_eval, "read_login_env", login)
    monkeypatch.setattr(runner, "_attempt", attempt)
    model = "claude_code:opus"
    save_report(tmp_path / "past.json", _report(model, time.time(), (_outcome(20, None),)))
    report, path = await cli_eval.play_and_save(
        EvalRunCommand(name="eval-run", model=model, tasks=(task.id,), repeat=2, no_mcp_purposes=False, effort=None)
    )
    assert "Live eval week for claude_code: 20 / 8,000,000 tokens used." in capsys.readouterr().out
    assert report.outcomes == ()
    assert [entry.tokens for entry in load_report(path).unscored] == [10]
    assert weekly_tokens((load_report(tmp_path / "past.json"), load_report(path)), time.time()) == {"claude_code": 30}
