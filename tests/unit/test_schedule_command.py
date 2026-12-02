"""The pure parts of command schedules (item 2323): the goal that says what runs, the answer kept from the output, the
tool's arguments, and how making one is weighed: as running its command, at least of medium risk, marked as lasting."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from dotagent.agent.manager import model_to_go_on_with
from dotagent.config import ShellConfig
from dotagent.policy.types import ActionInfo
from dotagent.scheduler.command import command_answer, command_goal
from dotagent.store.models import COMMAND_MODEL, ScheduleCommand
from dotagent.tools.schedule import CreateArgs, command_create_action, schedule_command
from dotagent.tools.shell import ShellArgs, classify_shell

_SHELL: ShellConfig = ShellConfig(
    pass_env=[],
    login_env_timeout_s=10.0,
    default_timeout_s=120,
    max_timeout_s=1800,
    terminal_sessions=2,
    terminal_idle_s=600.0,
    sandbox=True,
    sandbox_unattended=True,
)


def test_the_goal_says_the_command_its_folder_and_its_time_limit() -> None:
    assert command_goal(ScheduleCommand(command="./run.sh", cwd="~/games", timeout_s=300)) == (
        "Run the command in ~/games, killed after 300 s: ./run.sh"
    )
    assert command_goal(ScheduleCommand(command="date", cwd=None, timeout_s=60)) == (
        "Run the command, killed after 60 s: date"
    )


def test_a_run_that_goes_on_from_a_command_firing_takes_the_main_model() -> None:
    """Item 2377: the run an Allow once on a command firing's kept step started, and a chat's next message after one,
    took ``command:shell`` and failed at once ("a command run carries no command")."""
    assert model_to_go_on_with(COMMAND_MODEL) is None
    assert model_to_go_on_with("deepseek:deepseek-chat") == "deepseek:deepseek-chat"


def test_the_answer_keeps_the_exit_line_and_the_end_of_the_output() -> None:
    assert command_answer("[exit 0 in 0.1s]", 10) == "[exit 0 in 0.1s]"
    assert command_answer("[exit 0 in 0.1s]\n  short\n", 10) == "[exit 0 in 0.1s]\nshort"
    assert (
        command_answer("[exit 1 in 2.0s]\n0123456789abcdef", 6) == "[exit 1 in 2.0s]\n[… 10 characters before]\nabcdef"
    )


@pytest.mark.parametrize(
    "fields",
    [
        {},
        {"goal": "Write the weekly digest to the notes.", "command": "./digest.sh"},
        {"goal": "Write the weekly digest to the notes.", "cwd": "~/reports"},
        {"goal": "Write the weekly digest to the notes.", "timeout_s": 60},
        {"command": "./digest.sh", "mode": "research"},
    ],
)
def test_a_schedule_takes_a_goal_or_a_command_and_the_commands_own_fields_only_with_it(
    fields: dict[str, str | int],
) -> None:
    with pytest.raises(ValidationError):
        CreateArgs.model_validate({"name": "Digest", "cron": "0 9 * * *", **fields})


def test_the_command_takes_the_shells_default_time_and_never_more_than_its_most() -> None:
    plain: CreateArgs = CreateArgs.model_validate({"name": "D", "command": "./d.sh", "cron": "0 9 * * *"})
    assert schedule_command(plain, _SHELL) == ScheduleCommand(command="./d.sh", cwd=None, timeout_s=120)
    long: CreateArgs = CreateArgs.model_validate(
        {"name": "D", "command": "./d.sh", "cwd": "/tmp", "timeout_s": 99999, "cron": "0 9 * * *"}
    )
    assert schedule_command(long, _SHELL) == ScheduleCommand(command="./d.sh", cwd="/tmp", timeout_s=1800)
    goal: CreateArgs = CreateArgs.model_validate({"name": "D", "goal": "Write the digest today.", "cron": "0 9 * * *"})
    assert schedule_command(goal, _SHELL) is None


# The shell's guard reads paths as macOS's kernel names them (O_EVTONLY): Linux leaves this one out.
@pytest.mark.macos
def test_making_one_is_weighed_as_its_command_at_least_medium_and_lasting(tmp_path: Path) -> None:
    reads: ActionInfo = classify_shell(ShellArgs(command="ls", cwd=None, timeout_s=None), tmp_path, (), ())
    made: ActionInfo = command_create_action("Daily", "every day at 09:00", reads)
    assert reads.risk == "safe"
    assert (made.tool, made.kind, made.risk, made.target) == ("schedule_create", "shell", "medium", "ls")
    assert made.flags == (*reads.flags, "persistence")
    assert made.summary.startswith('Schedule "Daily" (every day at 09:00, no model): Run: ls')
    deletes: ActionInfo = classify_shell(
        ShellArgs(command="rm -rf /nonexistent-dot-test/folder", cwd=None, timeout_s=None), tmp_path, (), ()
    )
    weighed: ActionInfo = command_create_action("Wipe", "every day at 09:00", deletes)
    assert weighed.risk == deletes.risk == "high"
    assert set(deletes.flags) < set(weighed.flags)
