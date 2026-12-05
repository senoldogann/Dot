"""Item 2646 (CFG-03 of the 2026-11-19 code review): a file tool's write of a job into the owner's
``~/Library/LaunchAgents``, which launchd starts at every login outside the sandbox, asks in every preset and in
Supervised; a yolo run and free mode waive it as any question (``test_freedom_contract.py`` holds that row). A write
elsewhere in the home folder is weighed as before."""

from pathlib import Path

import pytest

from dotagent.policy.engine import decide, route_for, supervised
from dotagent.policy.paths import CHANGES_LAUNCH_JOB, expand_path
from dotagent.policy.types import ActionInfo, Preset
from dotagent.tools.files import write_action


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder: Path = tmp_path / "home"
    (folder / "Library" / "LaunchAgents").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(folder))
    return folder


def _write(raw: str, workspace: Path) -> ActionInfo:
    return write_action("write_file", expand_path(raw, workspace), workspace, (), (), "Write")


@pytest.mark.parametrize("preset", ["aggressive", "balanced", "cautious"])
@pytest.mark.parametrize(
    "raw", ["~/Library/LaunchAgents/com.example.agent.plist", "~/library/launchagents/com.example.agent.plist"]
)
def test_a_write_of_a_launchd_job_asks_in_every_preset(home: Path, tmp_path: Path, preset: Preset, raw: str) -> None:
    workspace: Path = tmp_path / "workspace"
    workspace.mkdir()
    job: ActionInfo = _write(raw, workspace)
    assert job.risk == "high"
    assert "launch_job" in job.flags
    decision = decide(job, "task", False, preset, [], None)
    assert (decision.verdict, decision.source) == ("ask", "preset"), decision
    assert supervised(decision, job).verdict == "ask"
    assert route_for(decision, "ask") == "user"
    assert route_for(decision, "auto") == "reviewer"
    assert route_for(decision, "yolo") == "waived"


def test_a_launchd_folder_swapped_for_a_link_is_still_the_jobs_folder(home: Path, tmp_path: Path) -> None:
    """A run that made the folder a link to its workspace writes a job all the same: matched where it leads."""
    workspace: Path = tmp_path / "workspace"
    workspace.mkdir()
    jobs: Path = home / "Library" / "LaunchAgents"
    jobs.rmdir()
    jobs.symlink_to(workspace)
    job: ActionInfo = _write("~/Library/LaunchAgents/com.example.agent.plist", workspace)
    assert "launch_job" in job.flags
    assert decide(job, "task", False, "aggressive", [], None).verdict == "ask"


def test_a_write_elsewhere_in_the_home_is_unchanged(home: Path, tmp_path: Path) -> None:
    workspace: Path = tmp_path / "workspace"
    workspace.mkdir()
    for raw in ("~/notes/a.txt", "~/Library/LaunchAgentsOld/com.example.agent.plist"):
        elsewhere: ActionInfo = _write(raw, workspace)
        # The test's home is in the temporary folder, so a write there is ``low``; the real home's is ``medium``.
        assert "launch_job" not in elsewhere.flags, raw
        assert CHANGES_LAUNCH_JOB not in elsewhere.summary, raw
        assert decide(elsewhere, "task", False, "aggressive", [], None).verdict == "allow"


def test_a_job_linked_into_the_folder_is_a_job_by_its_link_and_by_its_target(home: Path, tmp_path: Path) -> None:
    """The security review of item 2646: a write through a link in the folder (a dotfiles folder's job) resolves to
    the file it leads to, and writing that file directly changes the job alike."""
    workspace: Path = tmp_path / "workspace"
    workspace.mkdir()
    dotfiles: Path = home / "dotfiles"
    dotfiles.mkdir()
    (dotfiles / "com.example.job.plist").write_text("<plist/>", encoding="utf-8")
    (home / "Library" / "LaunchAgents" / "com.example.job.plist").symlink_to(dotfiles / "com.example.job.plist")
    for raw in ("~/Library/LaunchAgents/com.example.job.plist", "~/dotfiles/com.example.job.plist"):
        job: ActionInfo = _write(raw, workspace)
        assert "launch_job" in job.flags, raw
        assert decide(job, "task", False, "aggressive", [], None).verdict == "ask", raw
    assert "launch_job" not in _write("~/dotfiles/other.plist", workspace).flags
