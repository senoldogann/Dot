"""The CLI logs a command's result without its arguments, and ``dotx stats`` counts those lines."""

import json
from collections import Counter
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from structlog.testing import capture_logs

from dotagent import cli
from dotagent.cli_commands import StatsCommand
from dotagent.cli_stats import cmd_stats, read_cli_command_counts, render_cli_command_counts
from dotagent.core.errors import DotError


def _prepare_cli(monkeypatch: pytest.MonkeyPatch, argv: list[str], dispatch) -> None:
    monkeypatch.setattr(cli.sys, "argv", argv)
    monkeypatch.setattr(cli, "ensure_layout", lambda: None)
    monkeypatch.setattr(cli, "configure_logging", lambda *_: None)
    monkeypatch.setattr(cli, "dispatch", dispatch)


def test_a_successful_command_logs_its_name_and_result_but_not_its_arguments(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def dispatch(_command) -> int:
        return 7

    _prepare_cli(monkeypatch, ["dotx", "run", "a private goal"], dispatch)
    with capture_logs() as logs, pytest.raises(SystemExit) as stopped:
        cli.main()

    assert stopped.value.code == 7
    [line] = [entry for entry in logs if entry["event"] == "cli_command_ran"]
    assert line["command"] == "run"
    assert line["exit_code"] == 7
    assert line["seconds"] >= 0
    assert "a private goal" not in str(line)


def test_a_raised_command_logs_the_exception_class_without_its_message(monkeypatch: pytest.MonkeyPatch) -> None:
    async def dispatch(_command) -> int:
        raise RuntimeError("private path or goal")

    _prepare_cli(monkeypatch, ["dotx", "run", "a private goal"], dispatch)
    with capture_logs() as logs, pytest.raises(RuntimeError, match="private path or goal"):
        cli.main()

    [line] = [entry for entry in logs if entry["event"] == "cli_command_ran"]
    assert line["command"] == "run"
    assert line["exit_code"] == 1
    assert line["error"] == "RuntimeError"
    assert "private" not in str(line)


def test_a_handled_dot_error_logs_its_class_with_the_exit_code(monkeypatch: pytest.MonkeyPatch) -> None:
    async def dispatch(_command) -> int:
        raise DotError("private path or goal", {})

    _prepare_cli(monkeypatch, ["dotx", "run", "a private goal"], dispatch)
    with capture_logs() as logs, pytest.raises(SystemExit) as stopped:
        cli.main()

    assert stopped.value.code == 2
    [line] = [entry for entry in logs if entry["event"] == "cli_command_ran"]
    assert line["command"] == "run"
    assert line["exit_code"] == 2
    assert line["error"] == "DotError"
    assert "private" not in str(line)


def test_the_daemon_command_is_not_logged(monkeypatch: pytest.MonkeyPatch) -> None:
    async def dispatch(_command) -> int:
        return 0

    _prepare_cli(monkeypatch, ["dotx", "daemon"], dispatch)
    monkeypatch.setattr(cli, "ensure_space_efficient_heap", lambda: None)
    with capture_logs() as logs, pytest.raises(SystemExit):
        cli.main()

    assert not [entry for entry in logs if entry["event"] == "cli_command_ran"]


def test_command_counts_read_both_log_files_and_ignore_invalid_or_out_of_window_lines(tmp_path: Path) -> None:
    log_file = tmp_path / "dotx.log"
    start = datetime(2026, 12, 1, tzinfo=UTC)
    end = start + timedelta(days=3)

    def line(at: datetime, command: str, event: str = "cli_command_ran") -> str:
        return json.dumps({"timestamp": at.isoformat(), "event": event, "command": command})

    (tmp_path / "dotx.log.1").write_text(
        "\n".join(
            [
                line(start - timedelta(seconds=1), "old"),
                line(start, "run"),
                "not json",
                json.dumps({"timestamp": "not a timestamp", "event": "cli_command_ran", "command": "bad"}),
            ]
        ),
        encoding="utf-8",
    )
    log_file.write_text(
        "\n".join(
            [
                line(start + timedelta(days=1), "run"),
                line(start + timedelta(days=2), "stats"),
                line(end, "future"),
                line(start, "not-a-command", "other_event"),
            ]
        ),
        encoding="utf-8",
    )

    counts = read_cli_command_counts(log_file, start.timestamp(), end.timestamp())
    assert counts == Counter({"run": 2, "stats": 1})
    assert render_cli_command_counts(counts, 3) == [
        "",
        "Commands run in the last 3 days:",
        "      2  run",
        "      1  stats",
    ]


async def test_stats_includes_command_counts_in_its_output(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("dotagent.cli_stats.collect_statistics", lambda *_: None)
    monkeypatch.setattr("dotagent.cli_stats.render_stats", lambda *_: ["Existing stats"])
    monkeypatch.setattr("dotagent.cli_stats.read_cli_command_counts", lambda *_: Counter({"run": 2}))

    code = await cmd_stats(StatsCommand(name="stats", days=3, by="tool", run=None))

    assert code == 0
    assert capsys.readouterr().out.splitlines() == [
        "Existing stats",
        "",
        "Commands run in the last 3 days:",
        "      2  run",
    ]
