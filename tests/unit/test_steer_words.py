"""What a run is told about a message that reaches it while it works (item 2955): it answers one that changes the plan
or asks something in one short line, and takes in one that only adds detail with no reply. The line stands in the note
stored under the run's goal, never in the system prompt (item 1219), and only for a run the owner's message started in
the app."""

from pathlib import Path

from dotagent.agent.prompt import PromptInputs, build_system_prompt, collect_prompt_inputs, started_note
from dotagent.agent.resume import RESUME_SOURCE
from dotagent.scheduler import SCHEDULE_SOURCE
from dotagent.server import CLI_SOURCE, UI_SOURCE, VOICE_SOURCE
from dotagent.tools.delegate import DELEGATE_SOURCE
from dotagent.tools.meta import ASK_USER_TOOL, FINISH_TOOL
from dotagent.tools.team import TEAM_SOURCE

_STEER_LINE: str = "A message of theirs that reaches you while you work is read at your next step."
# One short sentence of the note, not a paragraph: the model reads it at every run.
_STEER_LINE_CHARS: int = 340


def _from(source: str) -> PromptInputs:
    return collect_prompt_inputs(
        "task", source, "aggressive", "yolo", "wait", False, False, Path("/tmp/work"), [], 0,
        ["shell", ASK_USER_TOOL, FINISH_TOOL], [], 0, [], None, (), (), None, "full",
    )  # fmt: skip


def test_a_run_started_in_the_app_is_told_to_answer_a_steer_that_changes_the_plan_in_one_line() -> None:
    for source in (UI_SOURCE, VOICE_SOURCE):
        told: str = started_note(_from(source))
        assert _STEER_LINE in told, source
        assert "changes the plan or asks something, answer it first in one short line of text" in told
        assert "when it only adds detail, take it in and add no reply" in told


def test_the_line_is_short_and_stands_in_the_runs_note_not_in_the_system_prompt() -> None:
    told: str = started_note(_from(UI_SOURCE))
    line: str = next(part for part in told.splitlines() if _STEER_LINE in part).removeprefix("- ")
    assert len(line) <= _STEER_LINE_CHARS, len(line)
    assert _STEER_LINE not in build_system_prompt(_from(UI_SOURCE))
    assert build_system_prompt(_from(UI_SOURCE)) == build_system_prompt(_from(SCHEDULE_SOURCE))


def test_a_run_the_owners_message_did_not_start_in_the_app_is_not_told_it() -> None:
    for source in (SCHEDULE_SOURCE, DELEGATE_SOURCE, TEAM_SOURCE, CLI_SOURCE, RESUME_SOURCE, "imessage"):
        assert _STEER_LINE not in started_note(_from(source)), source
