"""``dotx skills`` for the learned skills' life (item 585): the commands the parser knows, what ``versions`` shows (each
version with how it was made and the steps it changed), putting one back, pinning, resting and waking a skill, and
what ``dotx playbooks list`` says of a skill that rests, is pinned or was rewritten. Real files in a throwaway folder;
no model."""

import time
from pathlib import Path

import pytest

from dotagent.agent.playbooks import (
    Playbook,
    PlaybookMeta,
    list_playbooks,
    playbook_name,
    read_meta,
    save_meta,
    update_playbook,
    write_playbook,
)
from dotagent.agent.review import PlaybookDraft
from dotagent.cli import build_parser, parse_command
from dotagent.cli_commands import (
    SkillsKeepCommand,
    SkillsRestoreCommand,
    SkillsVersionsCommand,
)
from dotagent.cli_playbooks import dispatch, render_entry, render_list

DAY_S: float = 86400.0
KIND: str = "Manage a cold email campaign"
NAME: str = playbook_name(KIND)
OTHER: str = playbook_name("Track cold email progress")


def _draft(kind: str, *steps: str) -> PlaybookDraft:
    return PlaybookDraft(
        kind=kind,
        description=f"{kind}: what is done and where.",
        when="A goal that asks for a campaign.",
        steps=list(steps),
        parameters=["<list>: the contacts"],
    )


def _playbook(kind: str, run: str, *steps: str, tainted: bool = False) -> Playbook:
    return Playbook(
        name=playbook_name(kind),
        kind=kind,
        host="mail.example.com",
        draft=_draft(kind, *steps),
        run_id=run,
        agent_id=None,
        goal=f"Goal of {run}",
        written_at=time.time(),
        acting_steps=len(steps),
        tainted=tainted,
    )


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("DOT_HOME", str(tmp_path))
    return tmp_path / "playbooks"


def _say(command: str, *arguments: str) -> object:
    return parse_command(build_parser(), [command, *arguments])


def test_the_parser_knows_the_commands_of_a_skills_life_and_refuses_a_version_that_is_no_number() -> None:
    assert _say("skills", "versions", NAME) == SkillsVersionsCommand(name="skills-versions", skill=NAME)
    assert _say("skills", "restore", NAME, "2") == SkillsRestoreCommand(name="skills-restore", skill=NAME, version=2)
    for action in ("pin", "unpin", "rest", "wake"):
        assert _say("skills", action, NAME) == SkillsKeepCommand(name=f"skills-{action}", skill=NAME)  # type: ignore[arg-type]
    for refused in (["skills", "restore", NAME, "0"], ["skills", "restore", NAME, "two"], ["skills", "restore", NAME]):
        with pytest.raises(SystemExit):
            parse_command(build_parser(), refused)


async def test_versions_lists_each_with_how_it_was_made_and_the_steps_it_changed_and_restore_puts_one_back(
    home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write_playbook(home, _playbook(KIND, "run-1", "Open the inbox.", "Send the first mail."))
    update_playbook(home, NAME, _playbook(KIND, "run-2", "Open the inbox.", "Send the mails.", tainted=True))
    assert await dispatch(SkillsVersionsCommand(name="skills-versions", skill=NAME)) == 0
    shown: str = capsys.readouterr().out
    assert f"{NAME}: 2 versions" in shown
    assert "version 1" in shown and "learned, run run-1" in shown
    assert "version 2" in shown and "rewritten by a later run, run run-2, learned from third-party content" in shown
    assert "(current)" in shown.split("version 2")[1]
    assert "- Send the first mail." in shown and "+ Send the mails." in shown and "Open the inbox." not in shown
    assert "dotx skills restore <name> <version>" in shown

    assert await dispatch(SkillsRestoreCommand(name="skills-restore", skill=NAME, version=1)) == 0
    assert f"restored version 1 of {NAME} as version 3" in capsys.readouterr().out
    assert read_meta(home / NAME).version == 3 and read_meta(home / NAME).tainted is False
    # The version the skill has now, one that is not there and a skill that is not there say so and change nothing.
    for command, said in (
        (SkillsRestoreCommand(name="skills-restore", skill=NAME, version=3), "the one the skill has now"),
        (SkillsRestoreCommand(name="skills-restore", skill=NAME, version=9), "no such version"),
        (SkillsRestoreCommand(name="skills-restore", skill="learned-none", version=1), "no such learned skill"),
        (SkillsVersionsCommand(name="skills-versions", skill="learned-none"), "no such learned skill"),
    ):
        assert await dispatch(command) == 1
        assert said in capsys.readouterr().err
    assert read_meta(home / NAME).version == 3


async def test_pin_rest_and_wake_change_what_a_run_is_offered_and_the_listing_says_so(
    home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write_playbook(home, _playbook(KIND, "run-1", "Open the inbox."))
    old: PlaybookMeta = read_meta(home / NAME)
    long_ago: float = time.time() - 90 * DAY_S
    save_meta(home / NAME, old.model_copy(update={"written_at": long_ago, "updated_at": long_ago}))
    (entry,) = list_playbooks(home)
    assert "resting, no run read it for 60 days" in render_entry(entry, time.time(), 60)
    assert "wake" in render_list((entry,), home, time.time(), 60)[-1]

    for action, said in (
        ("pin", "pinned"),
        ("unpin", "took the pin off"),
        ("rest", "rests"),
        ("wake", "is awake"),
    ):
        assert await dispatch(SkillsKeepCommand(name=f"skills-{action}", skill=NAME)) == 0  # type: ignore[arg-type]
        assert said in capsys.readouterr().out
    after: PlaybookMeta = read_meta(home / NAME)
    assert (after.pinned, after.rested_at, after.woken_at is not None) == (False, None, True)
    (entry,) = list_playbooks(home)
    assert "resting" not in render_entry(entry, time.time(), 60)
    assert await dispatch(SkillsKeepCommand(name="skills-pin", skill="learned-none")) == 1
    assert "no such learned skill" in capsys.readouterr().err
    # A pinned skill says so, and a skill that was rewritten says its version.
    await dispatch(SkillsKeepCommand(name="skills-pin", skill=NAME))
    update_playbook(home, NAME, _playbook(KIND, "run-2", "Open the inbox first."))
    (entry,) = list_playbooks(home)
    assert "version 2, pinned" in render_entry(entry, time.time(), 60)
