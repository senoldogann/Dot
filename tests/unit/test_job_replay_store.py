"""The store of schedules' recordings (item 2742) holds what the red-team review asked of it: a replay plays only the
exact version it was bound to, a recording that names another schedule is refused, and deleting a schedule leaves a
linked folder alone. Real files in a throwaway folder."""

from pathlib import Path

import pytest

from dotagent.browser.job_replay import JobCandidate, JobRecording
from dotagent.browser.job_replay_store import (
    actions_root,
    bound_action,
    change_recording,
    forget_recordings,
    read_recording,
    write_action,
)
from dotagent.browser.site_actions import Draft, SiteAction, TrailEntry, action_of, trail_entry
from dotagent.browser.snapshot import SnapshotLine, parse_snapshot
from dotagent.browser.types import Step
from dotagent.core.errors import ToolExecutionError

_PAGE: str = """- main:
  - link "Listings" [ref=e2]
  - tab "Newest" [ref=e3]"""


def _action() -> SiteAction:
    lines: tuple[SnapshotLine, ...] = tuple(parse_snapshot(_PAGE))
    entries: tuple[TrailEntry, ...] = (
        trail_entry(
            [Step(action="click", ref="e2")],
            lines,
            ("https://jobs.example/home", "https://jobs.example/l"),
            (),
            frozenset(),
        ),
        trail_entry(
            [Step(action="click", ref="e3")],
            lines,
            ("https://jobs.example/l", "https://jobs.example/l"),
            (),
            frozenset(),
        ),
    )
    draft: Draft = Draft(
        name="job-sch_1", description="Recorded", params={}, run_id="run_1", tainted=False, created_at=1.0
    )
    return action_of(entries, draft, 1)


def test_a_replay_plays_only_the_bound_version_as_it_was_bound(tmp_path: Path) -> None:
    placed, digest = write_action(tmp_path, "sch_1", _action())
    assert bound_action(tmp_path, "sch_1", placed.site, placed.name, placed.version, digest) == placed
    # A version written over the bound one's file afterwards (a planted change) is not played.
    path: Path = actions_root(tmp_path, "sch_1") / placed.site / placed.name / f"v{placed.version}.json"
    path.write_text(path.read_text(encoding="utf-8").replace("Recorded", "Changed"), encoding="utf-8")
    assert bound_action(tmp_path, "sch_1", placed.site, placed.name, placed.version, digest) is None


def test_a_recording_that_names_another_schedule_is_refused(tmp_path: Path) -> None:
    other: JobRecording = JobRecording(
        schedule_id="sch_2",
        binding=None,
        candidate=JobCandidate(steps_sha256="a" * 64, goal_sha256="b" * 64, run_id="run_1", seen_at=1.0),
    )
    change_recording(tmp_path, "sch_1", lambda _: other)
    with pytest.raises(ToolExecutionError, match="names another schedule"):
        read_recording(tmp_path, "sch_1")


def test_forgetting_a_schedule_deletes_its_folder_but_not_through_a_link(tmp_path: Path) -> None:
    write_action(tmp_path, "sch_1", _action())
    forget_recordings(tmp_path, "sch_1")
    assert read_recording(tmp_path, "sch_1") is None and not (tmp_path / "sch_1").exists()
    elsewhere: Path = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / "keep.txt").write_text("kept", encoding="utf-8")
    (tmp_path / "sch_3").symlink_to(elsewhere, target_is_directory=True)
    forget_recordings(tmp_path, "sch_3")
    assert (elsewhere / "keep.txt").read_text(encoding="utf-8") == "kept"
