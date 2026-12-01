"""The flags of ``dotx run`` and ``dotx prune`` as the parser takes and describes them (item 558)."""

import pytest

from dotagent.cli import build_parser, parse_command
from dotagent.cli_commands import (
    EvalAblateCommand,
    EvalFromRunCommand,
    RunCommand,
    ServiceInstallCommand,
    SkillsLintCommand,
    StatsCommand,
)


def test_stats_takes_the_tool_health_view() -> None:
    command = parse_command(build_parser(), ["stats", "--by", "tool", "--days", "7"])
    assert isinstance(command, StatsCommand)
    assert command.by == "tool"
    assert command.days == 7


def test_eval_from_run_takes_a_run_and_an_out_path() -> None:
    command = parse_command(build_parser(), ["eval", "from-run", "run-799", "--out", "/tmp/eval-draft.md"])
    assert isinstance(command, EvalFromRunCommand)
    assert command.run_id == "run-799"
    assert command.out == "/tmp/eval-draft.md"


def test_skills_lint_takes_the_skills_it_lints() -> None:
    linted = parse_command(build_parser(), ["skills", "lint", "memo", "learned-x"])
    assert isinstance(linted, SkillsLintCommand)
    assert linted.names == ("memo", "learned-x")


def test_eval_ablate_takes_what_it_ablates_and_the_cases() -> None:
    command = parse_command(
        build_parser(), ["eval", "ablate", "--skill", "memo", "--parts", "--case", "real-1", "--case", "owner-2"]
    )
    assert isinstance(command, EvalAblateCommand)
    assert (command.skill, command.note, command.parts, command.cases) == ("memo", None, True, ("real-1", "owner-2"))


def test_a_run_takes_no_campaign_flags(capsys: pytest.CaptureFixture[str]) -> None:
    """Item 2309 removed campaigns: ``--standing`` and ``--browser`` are no flags of ``dotx run`` any more."""
    for flags in (["--standing"], ["--browser", "own"]):
        with pytest.raises(SystemExit):
            parse_command(build_parser(), ["run", *flags, "tidy the downloads"])
        assert "unrecognized arguments" in capsys.readouterr().err
    assert isinstance(parse_command(build_parser(), ["run", "tidy the downloads"]), RunCommand)


def test_service_install_takes_the_launcher_the_desktop_app_carries() -> None:
    """Item 575: ``--launcher`` names the prebuilt program for Dot.app; left out, it is none (and DOT_APP_LAUNCHER, or
    clang, decides)."""
    named = parse_command(build_parser(), ["service", "install", "--launcher", "/Applications/Dot.app/launcher"])
    assert isinstance(named, ServiceInstallCommand) and named.launcher == "/Applications/Dot.app/launcher"
    plain = parse_command(build_parser(), ["service", "install"])
    assert isinstance(plain, ServiceInstallCommand) and plain.launcher is None


def test_the_help_of_prune_names_everything_that_apply_deletes(capsys: pytest.CaptureFixture[str]) -> None:
    """An owner who reads ``--help`` to free screenshot space must see that the timelines of old runs and the journals
    that ``dotx undo`` takes changes back from go too."""
    with pytest.raises(SystemExit):
        build_parser().parse_args(["prune", "--help"])
    said: str = " ".join(capsys.readouterr().out.split())
    for part in ("events", "retention_days", "screenshot", "undo_keep_days", "no longer be taken back", "free space"):
        assert part in said, part
