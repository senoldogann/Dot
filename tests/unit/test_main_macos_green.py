"""scripts/main_macos_green.py: the verdict on main's newest commit from its macOS runs, and the issue's words."""

import importlib.util
import json
from pathlib import Path
from types import ModuleType

import pytest

_SCRIPT: Path = Path(__file__).resolve().parents[2] / "scripts" / "main_macos_green.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("main_macos_green", _SCRIPT)
    assert spec is not None and spec.loader is not None
    module: ModuleType = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


green = _load()


def _run(workflow: str, status: str, conclusion: str, failed: tuple[str, ...] = ()) -> object:
    return green.Run(
        workflow=workflow, status=status, conclusion=conclusion, url=f"https://x/{workflow}", failed_jobs=failed
    )


def test_a_finished_gate_that_passed_is_green_and_one_that_failed_is_red() -> None:
    assert green.verdict([_run("gate.yml", "completed", "success")]) == "green"
    assert green.verdict([_run("gate.yml", "completed", "success"), _run("ios.yml", "completed", "success")]) == "green"
    assert green.verdict([_run("gate.yml", "completed", "failure", ("browser (pages)",))]) == "red"
    assert green.verdict([_run("gate.yml", "completed", "success"), _run("ios.yml", "completed", "cancelled")]) == "red"


def test_no_gate_run_yet_or_one_still_going_is_pending_but_a_failure_already_is_red() -> None:
    assert green.verdict([]) == "pending"
    assert green.verdict([_run("ios.yml", "completed", "success")]) == "pending"
    assert green.verdict([_run("gate.yml", "in_progress", "")]) == "pending"
    assert green.verdict([_run("gate.yml", "completed", "success"), _run("ios.yml", "queued", "")]) == "pending"
    assert green.verdict([_run("gate.yml", "in_progress", ""), _run("ios.yml", "completed", "failure")]) == "red"


def test_the_issue_names_each_failed_run_and_its_jobs() -> None:
    body: str = green.report_body(
        "abc123",
        [
            _run("gate.yml", "completed", "failure", ("gate", "browser (phone 2)")),
            _run("ios.yml", "completed", "success"),
        ],
    )
    assert "abc123" in body
    assert "gate.yml: failure (gate, browser (phone 2)) https://x/gate.yml" in body
    assert "ios.yml" not in body


def test_the_report_reads_its_own_unfinished_run_from_the_other_jobs() -> None:
    done = {"status": "completed", "conclusion": "success"}
    jobs = [
        {"name": "gate", **done},
        {"name": "browser (pages)", **done},
        {"name": "main-health", "status": "in_progress", "conclusion": None},
    ]
    assert green.this_run("gate.yml", "u", jobs).conclusion == "success"
    assert green.verdict([green.this_run("gate.yml", "u", jobs)]) == "green"
    jobs[1] = {"name": "browser (pages)", "status": "completed", "conclusion": "failure"}
    run = green.this_run("gate.yml", "u", jobs)
    assert (run.conclusion, run.failed_jobs) == ("failure", ("browser (pages)",))
    assert green.verdict([run]) == "red"


def _listed(run_id: int, created: str, status: str, conclusion: str | None) -> dict[str, object]:
    return {"id": run_id, "created_at": created, "status": status, "conclusion": conclusion}


def test_the_browser_suite_speaks_by_its_newest_finished_run_that_was_not_cancelled() -> None:
    """Item 1936: a red night counts for main until a later whole-suite run passes; one still going (hours, every night)
    is not waited for, and one a newer run cancelled says nothing."""
    assert "browser.yml" in green.WORKFLOWS
    runs = [
        _listed(4, "2026-11-27T01:44:00Z", "in_progress", None),
        _listed(3, "2026-11-26T20:00:00Z", "completed", "cancelled"),
        _listed(2, "2026-11-26T01:44:00Z", "completed", "failure"),
        _listed(1, "2026-11-25T01:44:00Z", "completed", "success"),
    ]
    assert green.newest("browser.yml", runs, None) == runs[2]
    # The night's own report job reads its own run, still going.
    assert green.newest("browser.yml", runs, "4") == runs[0]
    assert green.newest("browser.yml", [runs[0], runs[1]], None) is None
    # The gate and ios.yml take their newest run, whatever its state.
    assert green.newest("gate.yml", runs, None) == runs[0]
    assert "head_sha=abc" in green.query("gate.yml", "abc")
    assert "event=push" in green.query("ios.yml", "abc")
    assert "head_sha" not in green.query("browser.yml", "abc") and "event" not in green.query("browser.yml", "abc")


def test_a_red_night_keeps_main_red_though_its_gate_passed() -> None:
    gate = _run("gate.yml", "completed", "success")
    assert green.verdict([gate, _run("browser.yml", "completed", "failure", ("browser",))]) == "red"
    assert green.verdict([gate, _run("browser.yml", "completed", "success")]) == "green"


def test_the_red_runs_are_the_failed_ones_by_the_id_of_their_page() -> None:
    runs: list[object] = [
        green.Run("gate.yml", "completed", "failure", "https://github.com/o/r/actions/runs/101", ("smoke",)),
        green.Run("ios.yml", "completed", "success", "https://github.com/o/r/actions/runs/102", ()),
        green.Run("browser.yml", "in_progress", "", "https://github.com/o/r/actions/runs/103", ()),
    ]
    assert green.red_run_ids(runs) == frozenset({101})
    assert green.run_ids("- gate.yml: failure (smoke) https://github.com/o/r/actions/runs/19876543210\n") == frozenset(
        {19876543210}
    )


def test_while_main_s_runs_are_to_come_the_open_issue_keeps_it_red(monkeypatch: pytest.MonkeyPatch) -> None:
    """A merge made while main's newest runs had not finished went in over the red of the commit before."""
    pending: list[object] = [green.Run("gate.yml", "in_progress", "", "https://github.com/o/r/actions/runs/7", ())]
    # No browser run here is flaky (item 2477), and the test asks GitHub nothing.
    monkeypatch.setattr(green, "flaky_browser_run", lambda: None)
    monkeypatch.setattr(green, "_cancelled", lambda run_id: False)
    monkeypatch.setattr(green, "_main_sha", lambda: "abc")
    monkeypatch.setattr(green, "_runs", lambda sha, current: pending)
    monkeypatch.setattr(green, "_open_issue", lambda: 42)
    monkeypatch.setattr(green, "_latest_report", lambda number: "failed: https://github.com/o/r/actions/runs/5\n")
    assert green.red_now() == frozenset({5})
    monkeypatch.setattr(green, "_open_issue", lambda: None)
    assert green.red_now() == frozenset()
    monkeypatch.setattr(green, "_open_issue", lambda: 42)
    monkeypatch.setattr(green, "_latest_report", lambda number: "no link")
    with pytest.raises(RuntimeError, match="links no run"):
        green.red_now()


def test_a_finished_green_commit_is_not_red_whatever_the_issue_says(monkeypatch: pytest.MonkeyPatch) -> None:
    done: list[object] = [green.Run("gate.yml", "completed", "success", "https://github.com/o/r/actions/runs/8", ())]
    monkeypatch.setattr(green, "_main_sha", lambda: "abc")
    monkeypatch.setattr(green, "_runs", lambda sha, current: done)
    monkeypatch.setattr(green, "_open_issue", lambda: 42)
    assert green.red_now() == frozenset()


def test_the_browser_suite_is_started_again_from_the_commit_of_its_failed_run_only() -> None:
    """gate.yml's `browser-suite` starts browser.yml on main when the run that speaks for main failed: it diffs from
    that run's commit. A run still going or cancelled does not speak; a passed one gives nothing to start."""
    failed = {**_listed(2, "2026-11-26T01:44:00Z", "completed", "failure"), "head_sha": "bad"}
    passed = {**_listed(1, "2026-11-25T01:44:00Z", "completed", "success"), "head_sha": "good"}
    going = {**_listed(3, "2026-11-27T01:44:00Z", "in_progress", None), "head_sha": "new"}
    assert green.red_browser_sha([going, failed, passed]) == "bad"
    assert green.red_browser_sha([going, passed]) == ""
    assert green.red_browser_sha([]) == ""


def test_the_failed_tests_are_read_from_a_pytest_log_with_its_colours() -> None:
    log: str = (
        "2026-12-03T00:00:00Z \x1b[31mFAILED\x1b[0m tests/smoke/test_a.py::test_one - AssertionError: no\n"
        "2026-12-03T00:00:01Z FAILED tests/smoke/test_b.py::test_two[chromium]\n"
        "2026-12-03T00:00:02Z ERROR tests/smoke/test_c.py::test_three - ImportError\n"
        "2026-12-03T00:00:02Z FAILED tests/smoke/test_d.py::test_four[a phone - wide] - AssertionError\n"
        "2026-12-03T00:00:03Z 1 failed, 1 error, 2 passed\n"
    )
    assert green.failed_tests(log) == frozenset(
        {
            "tests/smoke/test_a.py::test_one",
            "tests/smoke/test_b.py::test_two[chromium]",
            "tests/smoke/test_c.py::test_three",
            "tests/smoke/test_d.py::test_four[a phone - wide]",
        }
    )


def _job(name: str, conclusion: str, *failed: str) -> object:
    return green.JobResult(job=name, conclusion=conclusion, failed=frozenset(failed))


S1, S4 = "browser (shard 1 of 4)", "browser (shard 4 of 4)"


def test_a_browser_red_is_flaky_only_when_each_failed_test_passed_in_another_attempt_at_the_commit() -> None:
    """Item 2477, the owner's decision of 2026-12-03: three attempts at one commit failed different tests."""
    night: tuple[object, ...] = (_job(S1, "success"), _job(S4, "failure", "t::takeover"))
    second: tuple[object, ...] = (_job(S1, "failure", "t::controls"), _job(S4, "success"))
    rerun: tuple[object, ...] = (_job(S1, "failure", "t::voice"),)
    # Each test failed once, and the same shard passed or failed on other tests in another attempt.
    assert green.only_flaky([night, second, rerun])
    assert green.only_flaky([night, second])
    # A test that failed in two attempts at the commit is a red that stands.
    assert not green.only_flaky([night, (_job(S1, "success"), _job(S4, "failure", "t::takeover"))])
    # One attempt alone tells nothing, nor an attempt that never ran the test's shard (a push's partial run).
    assert not green.only_flaky([second])
    assert not green.only_flaky([(_job("browser (pages)", "success"),), second])
    # An earlier attempt whose same shard broke before its tests shows nothing either.
    assert not green.only_flaky([(_job(S1, "failure"),), second])


def test_a_job_that_did_not_pass_and_names_no_test_keeps_the_red() -> None:
    passed: tuple[object, ...] = (_job(S1, "success"), _job(S4, "success"))
    assert not green.only_flaky([passed, (_job(S1, "failure", "t::voice"), _job(S4, "failure"))])
    assert not green.only_flaky([passed, (_job(S1, "failure", "t::voice"), _job(S4, "timed_out"))])
    assert not green.only_flaky([passed, (_job(S1, "cancelled"),)])


def test_the_browser_runs_at_the_commit_of_the_run_that_speaks_for_main_are_all_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runs: list[dict[str, object]] = [
        {"id": 2, "head_sha": "abc", "status": "completed", "conclusion": "failure", "created_at": "2026-12-03T02"},
        {"id": 1, "head_sha": "abc", "status": "completed", "conclusion": "failure", "created_at": "2026-12-03T01"},
        {"id": 0, "head_sha": "old", "status": "completed", "conclusion": "failure", "created_at": "2026-12-02T01"},
    ]
    attempts: dict[int, list[tuple[object, ...]]] = {
        1: [(_job(S1, "success"), _job(S4, "failure", "t::takeover"))],
        2: [(_job(S1, "failure", "t::controls"), _job(S4, "success"))],
        0: [(_job(S1, "failure", "t::controls"),)],
    }
    monkeypatch.setattr(green, "_listed_runs", lambda workflow, sha: runs)
    monkeypatch.setattr(green, "_attempt_results", lambda run: attempts[int(str(run["id"]))])
    assert green.flaky_browser_run() == 2
    # The newest run failing a test the older run at the commit failed too is a red that stands.
    attempts[1] = [(_job(S1, "failure", "t::controls"), _job(S4, "success"))]
    assert green.flaky_browser_run() is None


def test_a_flaky_browser_red_holds_no_merge_while_the_new_commit_is_checked_nor_once_it_is_red(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The pre-push review of item 2477: while main's newest commit is pending, the open issue's report links the
    browser run; a flaky one is left out there too, and the gate's red is never left out."""
    monkeypatch.setattr(green, "_main_sha", lambda: "new")
    monkeypatch.setattr(green, "flaky_browser_run", lambda: 47)
    monkeypatch.setattr(green, "_open_issue", lambda: 9)
    monkeypatch.setattr(green, "_cancelled", lambda run_id: False)
    monkeypatch.setattr(
        green,
        "_latest_report",
        lambda number: "- browser.yml: https://x/actions/runs/47\n- gate.yml: https://x/actions/runs/12",
    )
    monkeypatch.setattr(green, "_runs", lambda sha, current: [_run("gate.yml", "in_progress", "")])
    assert green.red_now() == frozenset({12})
    monkeypatch.setattr(
        green,
        "_runs",
        lambda sha, current: [
            green.Run(
                workflow="gate.yml",
                status="completed",
                conclusion="success",
                url="https://x/actions/runs/13",
                failed_jobs=(),
            ),
            green.Run(
                workflow="browser.yml",
                status="completed",
                conclusion="failure",
                url="https://x/actions/runs/47",
                failed_jobs=("browser (shard 1 of 4)",),
            ),
        ],
    )
    assert green.red_now() == frozenset()
    monkeypatch.setattr(green, "flaky_browser_run", lambda: None)
    assert green.red_now() == frozenset({47})


def test_a_red_of_the_gate_alone_asks_github_nothing_more_and_stands(monkeypatch: pytest.MonkeyPatch) -> None:
    """The pre-push review of item 2477: a GitHub error in reading the browser runs must not block the fix of a gate's
    red, so the browser runs are read only when one of them is red."""

    def unreadable() -> int | None:
        raise RuntimeError("gh failed")

    monkeypatch.setattr(green, "flaky_browser_run", unreadable)
    monkeypatch.setattr(green, "_main_sha", lambda: "new")
    monkeypatch.setattr(
        green,
        "_runs",
        lambda sha, current: [
            green.Run("gate.yml", "completed", "failure", "https://x/actions/runs/12", ("gate",)),
            green.Run("browser.yml", "completed", "success", "https://x/actions/runs/47", ()),
        ],
    )
    assert green.red_now() == frozenset({12})
    monkeypatch.setattr(
        green, "_runs", lambda sha, current: [green.Run("gate.yml", "in_progress", "", "https://x/7", ())]
    )
    monkeypatch.setattr(green, "_open_issue", lambda: 9)
    monkeypatch.setattr(green, "_cancelled", lambda run_id: False)
    monkeypatch.setattr(green, "_latest_report", lambda number: "- gate.yml: failure (gate) https://x/actions/runs/12")
    assert green.red_now() == frozenset({12})


def test_check_says_a_flaky_browser_red_holds_no_merge(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    runs: list[object] = [
        green.Run("gate.yml", "completed", "success", "https://x/actions/runs/13", ()),
        green.Run("browser.yml", "completed", "failure", "https://x/actions/runs/47", ("browser (shard 1 of 4)",)),
    ]
    monkeypatch.setattr(green, "_main_sha", lambda: "abc")
    monkeypatch.setattr(green, "_runs", lambda sha, current: runs)
    monkeypatch.setattr(green, "flaky_browser_run", lambda: 47)
    assert green.main(["check"]) == 1
    assert "merges are not held by it" in capsys.readouterr().out
    monkeypatch.setattr(green, "flaky_browser_run", lambda: None)
    assert green.main(["check"]) == 1
    assert "merges are not held" not in capsys.readouterr().out


def test_a_run_cancelled_before_it_began_holds_no_merge_while_main_s_runs_come(monkeypatch: pytest.MonkeyPatch) -> None:
    """Item 2500: main's gate run at a commit was cancelled before any job began (a newer run replaced it), the issue's
    report linked it, and every merge was refused while the next commit's runs came. A run cancelled after a job began
    (a timeout, a stop) still holds merges."""
    monkeypatch.setattr(green, "_main_sha", lambda: "new")
    monkeypatch.setattr(green, "_runs", lambda sha, current: [_run("gate.yml", "in_progress", "")])
    monkeypatch.setattr(green, "_open_issue", lambda: 9)
    monkeypatch.setattr(
        green,
        "_latest_report",
        lambda number: "- gate.yml: cancelled () https://x/actions/runs/5\n- ios.yml: x https://x/actions/runs/6",
    )
    monkeypatch.setattr(green, "flaky_browser_run", lambda: None)
    monkeypatch.setattr(green, "_cancelled", lambda run_id: run_id == 5)
    assert green.red_now() == frozenset({6})
    monkeypatch.setattr(green, "_cancelled", lambda run_id: False)
    assert green.red_now() == frozenset({5, 6})


def _cancelled_job(name: str, ended: str) -> dict[str, object]:
    return {"name": name, "status": "completed", "conclusion": "cancelled", "started_at": "x", "completed_at": ended}


def _fake_github(monkeypatch: pytest.MonkeyPatch, answers: dict[str, object]) -> None:
    """``_gh`` answering the run (``run``), its jobs (``jobs``) and main's runs of its workflow (``group``) as JSON."""

    def gh(arguments: list[str]) -> str:
        if "/actions/workflows/" in arguments[1]:
            return json.dumps({"workflow_runs": answers["group"]})
        if "/jobs?" in arguments[1]:
            return json.dumps({"jobs": answers["jobs"]})
        return json.dumps(answers["run"])

    monkeypatch.setattr(green, "_gh", gh)


def _cancelled_run(workflow: str, event: str) -> dict[str, object]:
    return {
        "id": 5,
        "event": event,
        "conclusion": "cancelled",
        "path": f".github/workflows/{workflow}",
        "created_at": "2026-12-05T10:00:00Z",
    }


def test_a_cancelled_run_counts_as_never_begun_only_when_no_job_started(monkeypatch: pytest.MonkeyPatch) -> None:
    answers: dict[str, object] = {"run": _cancelled_run("gate.yml", "push"), "group": []}
    _fake_github(monkeypatch, answers)
    answers["jobs"] = [{"name": "gate", "status": "completed", "conclusion": "cancelled", "started_at": None}]
    assert green._cancelled(5)
    answers["jobs"] = [_cancelled_job("gate", "2026-12-05T10:30:00Z"), _cancelled_job("smoke", "2026-12-05T10:30:00Z")]
    assert not green._cancelled(5)
    answers["run"] = {**_cancelled_run("gate.yml", "push"), "conclusion": "failure"}
    answers["jobs"] = []
    assert not green._cancelled(5)


def test_a_run_cancelled_for_a_newer_run_of_main_says_nothing_though_its_jobs_began(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A newer push to main cancels the gate's run still going (gate.yml's concurrency): its jobs had begun, and its red
    holds no merge, as the newer run tests all it would have. A cancelled run of the browser suite, which no newer run
    cancels, is a stop; so is a cancelled night of ios.yml, whose whole runs have a group of their own."""
    answers: dict[str, object] = {"jobs": [_cancelled_job("gate", "2026-12-05T10:00:17Z")]}
    _fake_github(monkeypatch, answers)
    for workflow in ("gate.yml", "ios.yml", "browser.yml"):
        answers["run"] = _cancelled_run(workflow, "push")
        answers["group"] = [{"id": 6, "event": "push", "created_at": "2026-12-05T10:00:16Z"}]
        assert green._cancelled(5) is (workflow != "browser.yml")
    answers["run"] = _cancelled_run("ios.yml", "schedule")
    assert not green._cancelled(5)


def test_a_stopped_red_stands_whatever_run_comes_after_it(monkeypatch: pytest.MonkeyPatch) -> None:
    """A job of main's gate run timed out, or was stopped by hand, with no newer run made: its red stands (item 2500).
    A run made after that cancel (the next push, a run by hand, dependabot-merge.yml's start of main's run) did not
    cancel it, and a fork's pull request from a branch named main, listed under `branch=main` too, never does."""
    answers: dict[str, object] = {
        "run": _cancelled_run("gate.yml", "push"),
        "jobs": [_cancelled_job("gate", "2026-12-05T10:30:00Z")],
    }
    _fake_github(monkeypatch, answers)
    answers["group"] = [{"id": 9, "event": "workflow_dispatch", "created_at": "2026-12-05T10:45:00Z"}]
    assert not green._cancelled(5)
    answers["group"] = [{"id": 9, "event": "pull_request", "created_at": "2026-12-05T10:10:00Z"}]
    assert not green._cancelled(5)
    # The same fork's run beside main's own run that did cancel it: main's own run decides.
    answers["group"] = [
        {"id": 9, "event": "pull_request", "created_at": "2026-12-05T10:31:00Z"},
        {"id": 8, "event": "push", "created_at": "2026-12-05T10:29:59Z"},
    ]
    assert green._cancelled(5)


def test_a_newer_run_of_its_group_made_by_the_cancel_is_what_makes_a_cancelled_run_replaced() -> None:
    run: dict[str, object] = {"id": 5, "created_at": "2026-12-05T10:00:00Z"}
    cancel: str = "2026-12-05T10:00:17Z"
    assert green.replaced(run, cancel, [{"id": 6, "created_at": "2026-12-05T10:00:16Z"}])
    assert not green.replaced(run, cancel, [{"id": 5, "created_at": "2026-12-05T10:00:00Z"}])
    assert not green.replaced(run, cancel, [])
    # Two pushes in the same second: the later run, by its id, replaced the earlier.
    assert green.replaced(run, cancel, [{"id": 6, "created_at": "2026-12-05T10:00:00Z"}])
    # Made after the cancel, or with no job cancelled, a newer run replaced nothing.
    assert not green.replaced(run, cancel, [{"id": 6, "created_at": "2026-12-05T10:00:18Z"}])
    assert not green.replaced(run, "", [{"id": 6, "created_at": "2026-12-05T10:00:16Z"}])
    # The run that came next cancelled it, though more pushes came after the cancel and the newest is later.
    later: list[dict[str, object]] = [
        {"id": 7, "created_at": "2026-12-05T10:05:00Z"},
        {"id": 6, "created_at": "2026-12-05T10:00:16Z"},
    ]
    assert green.replaced(run, cancel, later)
    # The gate's push and hand runs on main share one group; ios.yml's push runs alone; a pull request's never.
    runs: list[dict[str, object]] = [
        {"id": 3, "event": "push", "created_at": "2026-12-05T10:00:01Z"},
        {"id": 4, "event": "workflow_dispatch", "created_at": "2026-12-05T10:00:02Z"},
        {"id": 7, "event": "pull_request", "created_at": "2026-12-05T10:00:03Z"},
        {"id": 2, "event": "schedule", "created_at": "2026-12-05T10:00:04Z"},
    ]
    assert green.in_group("gate.yml", runs) == runs[:2]
    assert green.in_group("ios.yml", runs) == runs[:1]
    assert green.in_group("browser.yml", runs) == []
    assert green.only_cancelled(
        "gate.yml", [{"name": "gate", "conclusion": "cancelled"}, {"name": "main-health", "conclusion": None}]
    )
    assert not green.only_cancelled(
        "gate.yml", [{"name": "gate", "conclusion": "failure"}, {"name": "main-health", "conclusion": None}]
    )
    assert (
        green.cancelled_at(
            [_cancelled_job("gate", "2026-12-05T10:00:17Z"), _cancelled_job("main-health", "2026-12-05T10:02:00Z")]
        )
        == "2026-12-05T10:00:17Z"
    )


def _listed_run(run_id: int, created: str, status: str, conclusion: str | None) -> dict[str, object]:
    return {
        **_listed(run_id, created, status, conclusion),
        "event": "push",
        "html_url": f"https://x/actions/runs/{run_id}",
    }


def test_the_report_of_a_run_cancelled_for_a_newer_one_leaves_the_issue(monkeypatch: pytest.MonkeyPatch) -> None:
    """The gate's `main-health` runs in a run a newer push cancelled (`always()`): its other jobs ended cancelled. It
    must not open the issue "main is red on macOS" for a commit the newer run tests; the newer run's report speaks."""
    old = _listed_run(7, "2026-12-05T10:00:00Z", "in_progress", None)
    newer = _listed_run(8, "2026-12-05T10:00:16Z", "queued", None)
    jobs: list[dict[str, object]] = [
        _cancelled_job("gate", "2026-12-05T10:00:17Z"),
        _cancelled_job("browser (pages)", "2026-12-05T10:00:17Z"),
        {"name": "main-health", "status": "in_progress", "conclusion": None},
    ]
    monkeypatch.setattr(green, "_listed_runs", lambda workflow, sha: [old] if workflow == "gate.yml" else [])
    monkeypatch.setattr(green, "_jobs", lambda run_id: jobs)
    monkeypatch.setattr(green, "_group_runs", lambda workflow, made, when: [newer])
    said: list[str] = []
    monkeypatch.setattr(green, "_report", lambda sha, verdict, runs: said.append(verdict))
    assert green.main(["report", "--sha", "old", "--this-run", "7"]) == 0
    assert said == ["pending"]
    # The same run stopped with no newer run made (a stop by hand, a timeout) is red, as before.
    monkeypatch.setattr(green, "_group_runs", lambda workflow, made, when: [old])
    assert green.main(["report", "--sha", "old", "--this-run", "7"]) == 0
    assert said == ["pending", "red"]


def test_a_finished_run_cancelled_for_a_newer_one_is_passed_over_by_check(monkeypatch: pytest.MonkeyPatch) -> None:
    old = _listed_run(7, "2026-12-05T10:00:00Z", "completed", "cancelled")
    newer = _listed_run(8, "2026-12-05T10:00:16Z", "in_progress", None)
    monkeypatch.setattr(green, "_listed_runs", lambda workflow, sha: [old] if workflow == "gate.yml" else [])
    monkeypatch.setattr(green, "_jobs", lambda run_id: [_cancelled_job("gate", "2026-12-05T10:00:17Z")])
    monkeypatch.setattr(green, "_group_runs", lambda workflow, made, when: [newer])
    assert green.main(["check", "--sha", "old"]) == 2
    monkeypatch.setattr(green, "_group_runs", lambda workflow, made, when: [old])
    assert green.main(["check", "--sha", "old"]) == 1


_RECORDED: Path = (
    Path(__file__).resolve().parents[1] / "fixtures" / "main_macos_green" / "cancelled_runs_2026_12_05.json"
)
# Main's gate runs of 2026-12-05 that #1810 named red: 2c04163d's, whose jobs a newer push cancelled, `ci` failing for
# them, 78256a3c's, cancelled before any job began, and 60cc3dc9's, cancelled after three of its macOS jobs passed.
_FIRST: int = 47542135050
_NEVER_BEGAN: int = 47542997074
_LATER: int = 47543632407


def _recorded() -> dict[str, object]:
    loaded: object = json.loads(_RECORDED.read_text())
    assert isinstance(loaded, dict)
    return loaded


def _recorded_github(monkeypatch: pytest.MonkeyPatch, recorded: dict[str, object]) -> list[str]:
    """``_gh`` answering from the recorded runs, their jobs and main's gate runs (``created=A..B`` keeps those made from
    A to B, as GitHub does); the issue calls are kept, in order, in the list returned."""
    runs = recorded["runs"]
    jobs = recorded["jobs"]
    listing = recorded["gate_runs_on_main"]
    assert isinstance(runs, dict) and isinstance(jobs, dict) and isinstance(listing, list)
    issue_calls: list[str] = []

    def gh(arguments: list[str]) -> str:
        if arguments[0] == "issue":
            issue_calls.append(arguments[1])
            return "[]" if arguments[1] == "list" else ""
        path: str = arguments[1]
        if "/actions/workflows/gate.yml/runs" in path:
            found: list[dict[str, object]] = list(listing)
            if "created=" in path:
                start, end = path.split("created=")[1].split("&")[0].split("..")
                found = [run for run in found if start <= str(run["created_at"]) <= end]
            if "head_sha=" in path:
                sha: str = path.split("head_sha=")[1].split("&")[0]
                found = [run for run in found if run["head_sha"] == sha]
            return json.dumps({"workflow_runs": found})
        if "/actions/workflows/" in path:
            return json.dumps({"workflow_runs": []})
        run_id: str = path.split("/actions/runs/")[1].split("/")[0]
        if "/jobs?" in path:
            return json.dumps({"jobs": jobs[run_id]})
        return json.dumps(runs[run_id])

    monkeypatch.setattr(green, "_gh", gh)
    return issue_calls


def test_recorded_runs_a_newer_push_cancelled_hold_no_merge(monkeypatch: pytest.MonkeyPatch) -> None:
    """#1810 held every merge with runs whose jobs a newer push to main cancelled: the newest gate run on main was made
    after the cancel (more merges had come), so it was taken for a stop. The run that came next cancelled each, so none
    holds a merge, nor one cancelled before it began; GitHub calling one `failure`, its `ci` red for its cancelled
    needs, changes nothing."""
    recorded: dict[str, object] = _recorded()
    _recorded_github(monkeypatch, recorded)
    assert green._cancelled(_FIRST)
    assert green._cancelled(_NEVER_BEGAN)
    assert green._cancelled(_LATER)
    runs = recorded["runs"]
    assert isinstance(runs, dict)
    runs[str(_FIRST)] = {**runs[str(_FIRST)], "conclusion": "failure"}
    assert green._cancelled(_FIRST)


def test_recorded_run_with_a_real_failure_or_no_newer_run_stays_red(monkeypatch: pytest.MonkeyPatch) -> None:
    """The same recorded run holds merges when one of its jobs failed for itself, a newer run or not, and when no run
    of main was made by its cancel (a timeout, a stop by hand, item 2500)."""
    recorded: dict[str, object] = _recorded()
    _recorded_github(monkeypatch, recorded)
    jobs = recorded["jobs"]
    listing = recorded["gate_runs_on_main"]
    assert isinstance(jobs, dict) and isinstance(listing, list)
    kept: list[dict[str, object]] = jobs[str(_LATER)]
    jobs[str(_LATER)] = [{**job, "conclusion": "failure"} if job["name"] == "gate" else job for job in kept]
    assert not green._cancelled(_LATER)
    jobs[str(_LATER)] = kept
    recorded["gate_runs_on_main"] = [run for run in listing if str(run["created_at"]) <= "2026-12-05T16:43:09Z"]
    _recorded_github(monkeypatch, recorded)
    assert not green._cancelled(_LATER)


def test_recorded_reports_of_runs_a_newer_push_cancelled_leave_the_issue(monkeypatch: pytest.MonkeyPatch) -> None:
    """ios.yml's report of 60cc3dc9 read the gate's finished run of that commit and opened "main is red on macOS"; the
    gate run's own report must not either. Both say pending and touch no issue. With no newer run made by its cancel
    the run's own report is red, and says it was cancelled, not that it failed."""
    sha: str = "60cc3dc955a44d42f1df3b93c5df9c5347f945eb"
    recorded: dict[str, object] = _recorded()
    issue_calls: list[str] = _recorded_github(monkeypatch, recorded)
    for current in ("47543632405", str(_LATER)):
        assert green._runs(sha, current) == []
        assert green.main(["report", "--sha", sha, "--this-run", current]) == 0
    assert issue_calls == ["list", "list"]
    listing = recorded["gate_runs_on_main"]
    assert isinstance(listing, list)
    recorded["gate_runs_on_main"] = [run for run in listing if str(run["created_at"]) <= "2026-12-05T16:43:09Z"]
    _recorded_github(monkeypatch, recorded)
    stood: list[object] = green._runs(sha, str(_LATER))
    assert [(run.conclusion, run.failed_jobs) for run in stood] == [("cancelled", ("gate", "browser (phone 2)", "ci"))]
