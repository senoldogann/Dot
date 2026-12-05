"""Whether main's newest commit has passed its macOS checks, and the one issue that says when it has not (item 1899).

A pull request runs the Linux checks alone (item 1886); the macOS suites (the gate's macOS unit and smoke tests, the
browser parts, the iPhone app's short set) run on the push to main that merges it. So the owner's Dot is updated only
from a commit whose macOS runs passed, and a red one is seen:

- ``check``: prints the verdict for main's newest commit (or ``--sha``) and exits 0 when it is green, 1 when a run of it
  failed and 2 while one is still to come. Run it before updating the owner's Dot (docs/development.md).
- ``browser-red``: prints the commit of the browser suite's run that speaks for main when that run failed, and nothing
  when it passed or there is none. gate.yml's run of a push to main starts the suite again when it prints a commit and
  the files changed since can affect the browser tests, so a fix clears a red night without a run by hand.
- ``report``: the last job of each macOS workflow on main runs it (``--this-run``: its own run, not finished while it
  runs, is read from its other jobs). A red verdict opens the issue "main is red on macOS", or adds a comment to the
  open one, with the runs and jobs that failed; a green one closes it; a pending one leaves it.

The runs read are the newest run of ``gate.yml`` on main for the commit (the push's own or a run by hand's), the
newest run of ``ios.yml`` for a push to main, whatever its commit: ios.yml runs only for a push that changed ``ios/``,
so its last verdict stands until a later push changes the app again (a commit that did not touch ``ios/`` does not make
a red iPhone run green), and the newest finished run of ``browser.yml`` on main (item 1936): the whole browser suite
runs each night, or by hand (``gh workflow run browser.yml --ref main``), and a push runs only the parts its files can
affect, so a red night stands until a later run of the whole suite passes. A browser run still going is not waited
for (it takes hours, every night), and one cancelled (a newer run replaced it) says nothing. A commit with no gate run
yet is pending: a newer push to main cancels main's run of the gate, or of ios.yml's push runs, still going or waiting
(gate.yml, ios.yml), so the newest commit's run is the one that comes. A run of either so cancelled, each of its jobs
that did not pass cancelled (its summary job aside, :func:`only_cancelled`) and a newer run of its group on main (a
push or a run by hand, never a pull request's) made after it and by the time its jobs were cancelled (:func:`replaced`),
says nothing of its commit (:func:`says_nothing`): it is passed over as if it had not run,
by ``check``, by ``report`` (its own run's report included, which then leaves the issue as it is) and by
:func:`red_now`.

A browser suite's red whose failed tests each passed in another attempt at the same commit is flaky (item 2477, the
owner's decision of 2026-12-03): :func:`red_now` leaves it out of the reds that hold merges, and ``check`` says so in a
line of its own while keeping its verdict for updating the owner's Dot.

Stdlib only, as the job that runs it installs nothing; GitHub is asked through ``gh``.
"""

import json
import re
import subprocess
import sys
from dataclasses import dataclass
from typing import Literal

ISSUE_TITLE: str = "main is red on macOS"
GATE: str = "gate.yml"
IOS: str = "ios.yml"
BROWSER: str = "browser.yml"
WORKFLOWS: tuple[str, ...] = (GATE, IOS, BROWSER)
GREEN: frozenset[str] = frozenset({"success", "skipped"})
# The job of each macOS workflow that runs ``report`` (gate.yml, ios.yml): its own run is read from its other jobs.
REPORT_JOB: str = "main-health"
_RUN_LINK: re.Pattern[str] = re.compile(r"/actions/runs/(\d+)")

Verdict = Literal["green", "red", "pending"]


@dataclass(frozen=True)
class Run:
    """The newest run of one workflow for the commit: its state, its page, and the jobs that failed in it."""

    workflow: str
    status: str
    conclusion: str
    url: str
    failed_jobs: tuple[str, ...]


def verdict(runs: list[Run]) -> Verdict:
    """Red when a finished run did not pass; pending while the gate has no run or one is not finished; else green."""
    if any(run.status == "completed" and run.conclusion not in GREEN for run in runs):
        return "red"
    if not any(run.workflow == GATE for run in runs) or any(run.status != "completed" for run in runs):
        return "pending"
    return "green"


def report_body(sha: str, runs: list[Run]) -> str:
    """The issue's words for a red commit: each run that failed and its failed jobs."""
    lines: list[str] = [f"main's commit {sha} failed on macOS:", ""]
    for run in runs:
        if run.status == "completed" and run.conclusion not in GREEN:
            jobs: str = ", ".join(run.failed_jobs) or "no job named"
            lines.append(f"- {run.workflow}: {run.conclusion} ({jobs}) {run.url}")
    lines += ["", "Fix main before anything else is merged; the owner's Dot is not updated until it is green."]
    return "\n".join(lines)


def run_ids(text: str) -> frozenset[int]:
    """The ids of the runs whose pages ``text`` links (``.../actions/runs/<id>``)."""
    return frozenset(int(found) for found in _RUN_LINK.findall(text))


def red_run_ids(runs: list[Run]) -> frozenset[int]:
    """The ids of the finished runs of ``runs`` that did not pass."""
    return frozenset(
        found for run in runs if run.status == "completed" and run.conclusion not in GREEN for found in run_ids(run.url)
    )


# A test id runs to its parameters' closing bracket, which may hold spaces; the rest of the line is the reason.
_FAILED_TEST: re.Pattern[str] = re.compile(
    r"\b(?:FAILED|ERROR) (tests/[^\s\[]+(?:\[[^\]\n]*\])?)(?= - |\s*$)", re.MULTILINE
)
_ESCAPE: re.Pattern[str] = re.compile(r"\x1b\[[0-9;]*m")
# The browser suite's jobs that run tests: its shards on a night's run, its parts on a push's (``browser (...)``); not
# the job that only says whether every shard passed, nor the report.
_TEST_JOB: str = "browser ("


@dataclass(frozen=True)
class JobResult:
    """How one test job of the browser suite ended in one attempt: its name (a shard's files are the same at one
    commit, ``scripts/browser_shards.py``), its conclusion, and the tests its log says failed or errored."""

    job: str
    conclusion: str
    failed: frozenset[str]


def failed_tests(log: str) -> frozenset[str]:
    """The tests a pytest log says failed or errored (its ``FAILED`` and ``ERROR tests/...`` lines), without colours."""
    return frozenset(_FAILED_TEST.findall(_ESCAPE.sub("", log)))


def _passed_in(test: str, job: str, earlier: list[JobResult]) -> bool:
    """Whether an earlier attempt shows ``test`` passed: the same job (the same files) passed there, or failed there
    naming its failures, ``test`` not among them."""
    return any(
        other.job == job
        and (
            other.conclusion == "success"
            or (other.conclusion == "failure" and other.failed and test not in other.failed)
        )
        for other in earlier
    )


def only_flaky(attempts: list[tuple[JobResult, ...]]) -> bool:
    """Whether the browser suite's newest attempt at a commit failed only on tests that passed in another attempt at
    the same commit (the owner's decision of 2026-12-03, item 2477): ``attempts`` are the test jobs of each finished
    attempt there, the newest last. The suite fails two or three different tests a run on the macOS runner, a test
    that failed in one attempt passing in the next, so a red that no test repeats says nothing of the commit.

    The red stands when a job of the newest attempt did not pass and names no failed test (it broke before its tests,
    timed out, was cancelled), when one of its failed tests failed in another attempt too, or when no other attempt
    shows that test passed: the same job passed there, or failed naming other tests. A push's partial run, whose jobs
    are other parts, shows nothing of a night's shard."""
    if len(attempts) < 2:
        return False
    newest: tuple[JobResult, ...] = attempts[-1]
    earlier: list[JobResult] = [job for attempt in attempts[:-1] for job in attempt]
    red: list[JobResult] = [job for job in newest if job.conclusion not in GREEN]
    if not red:
        return False
    for job in red:
        if job.conclusion != "failure" or not job.failed:
            return False
        for test in job.failed:
            if any(test in other.failed for other in earlier) or not _passed_in(test, job.job, earlier):
                return False
    return True


def _gh(arguments: list[str]) -> str:
    """``gh`` with the arguments; its error, with what was asked, when it fails."""
    done: subprocess.CompletedProcess[str] = subprocess.run(
        ["gh", *arguments], check=False, capture_output=True, text=True
    )
    if done.returncode != 0:
        raise RuntimeError(f"gh {' '.join(arguments)} failed ({done.returncode}): {done.stderr.strip()}")
    return done.stdout


def _main_sha() -> str:
    return _gh(["api", "repos/{owner}/{repo}/commits/main", "--jq", ".sha"]).strip()


def _jobs(run_id: str) -> list[dict[str, object]]:
    listed: object = json.loads(_gh(["api", f"repos/{{owner}}/{{repo}}/actions/runs/{run_id}/jobs?per_page=100"]))
    if not isinstance(listed, dict) or not isinstance(listed.get("jobs"), list):
        raise RuntimeError(f"the jobs of run {run_id} came back as {listed!r}")
    return [job for job in listed["jobs"] if isinstance(job, dict)]


def _failed(jobs: list[dict[str, object]]) -> tuple[str, ...]:
    return tuple(str(job.get("name")) for job in jobs if job.get("conclusion") not in (*GREEN, None))


# The job of each macOS workflow that only says whether its other jobs passed (gate.yml's `ci`, ios.yml's `ios`): it
# fails when one of them was cancelled, so its red beside cancelled jobs alone is no failure of its own.
SUMMARY_JOB: dict[str, str] = {GATE: "ci", IOS: "ios"}


def only_cancelled(workflow: str, jobs: list[dict[str, object]]) -> bool:
    """Whether a run of ``workflow`` with its ``jobs`` was cancelled and nothing in it failed: one of them, but the
    report's own, ended cancelled, and every other that did not pass did too, but the summary job
    (:data:`SUMMARY_JOB`), which fails for a cancelled one. A job that failed or has not ended keeps the run red,
    whatever cancelled the rest; a cancel no newer run made (a timeout, a stop) is told apart by :func:`replaced`.
    GitHub calls such a run ``cancelled`` or ``failure`` by how its summary job ended, so the jobs are read, not the
    run's conclusion."""
    judged: list[dict[str, object]] = [
        job for job in jobs if job.get("name") not in (REPORT_JOB, SUMMARY_JOB.get(workflow))
    ]
    return any(job.get("conclusion") == "cancelled" for job in judged) and all(
        job.get("conclusion") in (*GREEN, "cancelled") for job in judged
    )


# The events of a run of main in the group a newer run cancels an older one in (gate.yml, ios.yml). A pull request's
# run is never one: a fork's pull request from a branch named main is listed under `branch=main` too, and any GitHub
# user can make one (dependabot-merge.yml filters it out for the same reason). ios.yml's whole runs (the night's, by
# hand) have a group of their own, never cancelled for a newer run.
GROUP_EVENTS: dict[str, frozenset[str]] = {
    GATE: frozenset({"push", "workflow_dispatch"}),
    IOS: frozenset({"push"}),
}


def cancelled_at(jobs: list[dict[str, object]]) -> str:
    """When a run's ``jobs`` were cancelled: the latest end of those, but the report's own, that ended cancelled; ""
    when none did."""
    return max(
        (
            str(job.get("completed_at") or "")
            for job in jobs
            if job.get("name") != REPORT_JOB and job.get("conclusion") == "cancelled"
        ),
        default="",
    )


def _made(run: dict[str, object]) -> tuple[str, int]:
    """When ``run`` was made, its id breaking a tie: two pushes in the same second make runs of the same time."""
    return str(run.get("created_at", "")), int(str(run.get("id") or 0))


def in_group(workflow: str, runs: list[dict[str, object]]) -> list[dict[str, object]]:
    """Those of ``runs`` (GitHub's runs of ``workflow`` listed under `branch=main`) in main's cancelling group
    (:data:`GROUP_EVENTS`)."""
    events: frozenset[str] = GROUP_EVENTS.get(workflow, frozenset())
    return [run for run in runs if run.get("event") in events]


def replaced(run: dict[str, object], when_cancelled: str, group: list[dict[str, object]]) -> bool:
    """Whether ``run`` of main, whose jobs were cancelled at ``when_cancelled``, was cancelled for a newer run of its
    group: one of ``group`` (:func:`in_group`) made after it and no later than the cancel. A newer run cancels the
    older at once, as it is made, so the run that came next is the one that did; the newest run of the group may have
    come long after, more pushes having followed, and says nothing of it. A job that timed out or a stop by hand, with
    no run of the group made by then, cancelled for no newer run, and that red stands (item 2500)."""
    if not when_cancelled:
        return False
    return any(_made(other) > _made(run) and str(other.get("created_at", "")) <= when_cancelled for other in group)


def _group_runs(workflow: str, made: str, when_cancelled: str) -> list[dict[str, object]]:
    """The runs of ``workflow``'s group on main made from ``made`` to ``when_cancelled`` (GitHub's `created` range
    counts both ends): the one that cancelled a run made at ``made`` is among them however many came later."""
    listed: object = json.loads(
        _gh(
            [
                "api",
                f"repos/{{owner}}/{{repo}}/actions/workflows/{workflow}/runs"
                f"?branch=main&created={made}..{when_cancelled}&per_page=100",
            ]
        )
    )
    if not isinstance(listed, dict) or not isinstance(listed.get("workflow_runs"), list):
        raise RuntimeError(
            f"the runs of {workflow} on main made from {made} to {when_cancelled} came back as {listed!r}"
        )
    return in_group(workflow, [r for r in listed["workflow_runs"] if isinstance(r, dict)])


def _replaced(workflow: str, run: dict[str, object], jobs: list[dict[str, object]]) -> bool:
    """Whether ``run`` of ``workflow`` on main, with its ``jobs``, was cancelled for a newer run of its group
    (:func:`replaced`). Only the gate and ios.yml's push runs cancel a run of main for a newer one; a cancelled run of
    the browser suite, or of ios.yml's whole runs, is a stop."""
    if run.get("event") not in GROUP_EVENTS.get(workflow, frozenset()):
        return False
    when_cancelled: str = cancelled_at(jobs)
    if not when_cancelled:
        return False
    return replaced(run, when_cancelled, _group_runs(workflow, str(run.get("created_at", "")), when_cancelled))


def says_nothing(workflow: str, run: dict[str, object], jobs: list[dict[str, object]]) -> bool:
    """Whether ``run`` of ``workflow`` on main, with its ``jobs``, says nothing of its commit: cancelled before any of
    its jobs began, as a newer waiting run replaces one (item 1011), or only cancelled (:func:`only_cancelled`, no job
    failed) for a newer run of its group (:func:`_replaced`), as a newer push to main cancels the gate's run, or
    ios.yml's push run, still going. A run with a failed job, or cancelled with no newer run made (a job that timed
    out, a stop), is red (item 2500)."""
    if run.get("conclusion") == "cancelled" and not any(job.get("started_at") for job in jobs):
        return True
    return only_cancelled(workflow, jobs) and _replaced(workflow, run, jobs)


def this_run(workflow: str, url: str, jobs: list[dict[str, object]]) -> Run:
    """The run the report job is part of, from its other jobs: it is not finished while the report runs."""
    others: list[dict[str, object]] = [job for job in jobs if job.get("name") != REPORT_JOB]
    failed: tuple[str, ...] = _failed(others)
    finished: bool = all(job.get("status") == "completed" for job in others)
    ended: str = "cancelled" if only_cancelled(workflow, others) else "failure"
    return Run(
        workflow=workflow,
        status="completed" if finished or failed else "in_progress",
        conclusion=ended if failed else "success" if finished else "",
        url=url,
        failed_jobs=failed,
    )


def query(workflow: str, sha: str) -> str:
    """Which runs of ``workflow`` on main are asked for: the gate's of this commit; the iPhone app's last of a push,
    whatever its commit; the browser suite's last few, whatever their event, as :func:`newest` skips some."""
    if workflow == GATE:
        return f"head_sha={sha}"
    if workflow == IOS:
        return "event=push&per_page=1"
    return "per_page=20"


def newest(workflow: str, runs: list[dict[str, object]], current: str | None) -> dict[str, object] | None:
    """The run of ``workflow`` that speaks for main, of those GitHub listed (``None`` when none does). The newest for
    the gate and ios.yml; for the browser suite the newest finished and not cancelled, or the run ``current`` (the
    report job's own) when it is listed, as a night's own report reads its own run."""
    if workflow == BROWSER:
        runs = [
            run
            for run in runs
            if (current is not None and str(run.get("id")) == current)
            or (run.get("status") == "completed" and run.get("conclusion") != "cancelled")
        ]
    return max(runs, key=lambda r: str(r.get("created_at", ""))) if runs else None


def red_browser_sha(runs: list[dict[str, object]]) -> str:
    """The commit of the browser suite's run that speaks for main (:func:`newest`) when it failed; "" when it passed or
    none was listed."""
    chosen: dict[str, object] | None = newest(BROWSER, runs, None)
    if chosen is None or chosen.get("conclusion") in GREEN:
        return ""
    return str(chosen.get("head_sha", ""))


def _listed_runs(workflow: str, sha: str) -> list[dict[str, object]]:
    listed: object = json.loads(
        _gh(["api", f"repos/{{owner}}/{{repo}}/actions/workflows/{workflow}/runs?branch=main&{query(workflow, sha)}"])
    )
    if not isinstance(listed, dict) or not isinstance(listed.get("workflow_runs"), list):
        raise RuntimeError(f"the runs of {workflow} for {sha} came back as {listed!r}")
    return [r for r in listed["workflow_runs"] if isinstance(r, dict)]


def _runs(sha: str, current: str | None) -> list[Run]:
    found: list[Run] = []
    for workflow in WORKFLOWS:
        runs: list[dict[str, object]] = _listed_runs(workflow, sha)
        chosen: dict[str, object] | None = newest(workflow, runs, current)
        if chosen is None:
            continue
        url: str = str(chosen.get("html_url", ""))
        if current is not None and str(chosen.get("id")) == current:
            jobs: list[dict[str, object]] = _jobs(current)
            if only_cancelled(workflow, jobs) and _replaced(workflow, chosen, jobs):
                print(
                    f"{workflow}: this run was cancelled for a newer run of main; it says nothing of {sha}",
                    file=sys.stderr,
                )
                continue
            found.append(this_run(workflow, url, jobs))
            continue
        status: str = str(chosen.get("status", ""))
        conclusion: str = str(chosen.get("conclusion") or "")
        jobs_done: list[dict[str, object]] = (
            _jobs(str(chosen["id"])) if status == "completed" and conclusion not in GREEN else []
        )
        if status == "completed" and conclusion not in GREEN and says_nothing(workflow, chosen, jobs_done):
            print(f"{workflow}: {url} was cancelled for a newer run of main; it says nothing of {sha}", file=sys.stderr)
            continue
        failed: tuple[str, ...] = _failed(jobs_done)
        found.append(Run(workflow=workflow, status=status, conclusion=conclusion, url=url, failed_jobs=failed))
    return found


def _job_failures(job: dict[str, object]) -> frozenset[str]:
    """The tests a failed job's log names. A log GitHub does not give (gone, or a runner that left none) names none, so
    the job counts as one that broke and its red stands (:func:`only_flaky`): an unread log never makes a red flaky."""
    try:
        log: str = _gh(["api", "--allow-escape-sequences", f"repos/{{owner}}/{{repo}}/actions/jobs/{job['id']}/logs"])
    except RuntimeError as error:
        print(f"the log of job {job.get('id')} could not be read, so its red stands: {error}", file=sys.stderr)
        return frozenset()
    return failed_tests(log)


def _attempt_results(run: dict[str, object]) -> list[tuple[JobResult, ...]]:
    """The test jobs of each attempt of the browser suite's ``run``, the first first, each failed one's log read for the
    tests it names (:func:`failed_tests`)."""
    found: list[tuple[JobResult, ...]] = []
    for attempt in range(1, int(str(run.get("run_attempt") or 1)) + 1):
        listed: object = json.loads(
            _gh(["api", f"repos/{{owner}}/{{repo}}/actions/runs/{run['id']}/attempts/{attempt}/jobs?per_page=100"])
        )
        if not isinstance(listed, dict) or not isinstance(listed.get("jobs"), list):
            raise RuntimeError(f"the jobs of attempt {attempt} of run {run['id']} came back as {listed!r}")
        jobs: list[JobResult] = []
        for job in listed["jobs"]:
            if not isinstance(job, dict) or not str(job.get("name", "")).startswith(_TEST_JOB):
                continue
            conclusion: str = str(job.get("conclusion") or job.get("status") or "")
            failed: frozenset[str] = _job_failures(job) if conclusion == "failure" else frozenset()
            jobs.append(JobResult(job=str(job["name"]), conclusion=conclusion, failed=failed))
        found.append(tuple(jobs))
    return found


def flaky_browser_run() -> int | None:
    """The id of the browser suite's run that speaks for main (:func:`newest`) when it failed only on tests that passed
    in another finished attempt at the same commit (:func:`only_flaky`), every run and rerun of the suite there read;
    ``None`` when it passed, none is listed, or its red stands."""
    runs: list[dict[str, object]] = _listed_runs(BROWSER, "")
    chosen: dict[str, object] | None = newest(BROWSER, runs, None)
    if chosen is None or chosen.get("conclusion") in GREEN:
        return None
    sha: object = chosen.get("head_sha")
    same: list[dict[str, object]] = sorted(
        (
            run
            for run in runs
            if run.get("head_sha") == sha and run.get("status") == "completed" and run.get("conclusion") != "cancelled"
        ),
        key=lambda run: (str(run.get("created_at", "")), str(run.get("id"))),
    )
    # The run that speaks for main last, so that its newest attempt is the one judged.
    same = [run for run in same if run.get("id") != chosen.get("id")] + [chosen]
    flaky: bool = only_flaky([attempt for run in same for attempt in _attempt_results(run)])
    return int(str(chosen["id"])) if flaky else None


def _open_issue() -> int | None:
    listed: object = json.loads(
        _gh(["issue", "list", "--state", "open", "--search", f'in:title "{ISSUE_TITLE}"', "--json", "number,title"])
    )
    if not isinstance(listed, list):
        raise RuntimeError(f"the open issues came back as {listed!r}")
    numbers: list[int] = [
        int(issue["number"]) for issue in listed if isinstance(issue, dict) and issue.get("title") == ISSUE_TITLE
    ]
    return min(numbers) if numbers else None


def _report(sha: str, said: Verdict, runs: list[Run]) -> None:
    issue: int | None = _open_issue()
    if said == "red":
        body: str = report_body(sha, runs)
        if issue is None:
            _gh(["issue", "create", "--title", ISSUE_TITLE, "--body", body])
        else:
            _gh(["issue", "comment", str(issue), "--body", body])
    elif said == "green" and issue is not None:
        _gh(["issue", "close", str(issue), "--comment", f"main's commit {sha} passed on macOS."])


def _latest_report(number: int) -> str:
    """The issue ``number``'s latest red report: its newest comment, or its body when it has none (each red verdict
    after the first is a comment, :func:`_report`)."""
    view: object = json.loads(_gh(["issue", "view", str(number), "--json", "body,comments"]))
    if not isinstance(view, dict):
        raise RuntimeError(f"the issue {number} came back as {view!r}")
    comments: object = view.get("comments")
    said: list[str] = (
        [str(comment.get("body") or "") for comment in comments if isinstance(comment, dict)]
        if isinstance(comments, list)
        else []
    )
    return said[-1] if said else str(view.get("body") or "")


def _cancelled(run_id: int) -> bool:
    """Whether the run ``run_id``, linked by the issue's report, says nothing of its commit (:func:`says_nothing`), so
    it holds no merge."""
    run: object = json.loads(_gh(["api", f"repos/{{owner}}/{{repo}}/actions/runs/{run_id}"]))
    if not isinstance(run, dict):
        raise RuntimeError(f"the run {run_id} came back as {run!r}")
    return says_nothing(str(run.get("path", "")).rsplit("/", 1)[-1], run, _jobs(str(run_id)))


def _without_flaky_browser(red: frozenset[int], browser: frozenset[int]) -> frozenset[int]:
    """``red`` without the browser suite's run that speaks for main when its red is only flaky tests
    (:func:`flaky_browser_run`). GitHub is asked only when one of ``browser``, the browser runs among the reds, is red:
    a red of the gate's or the iPhone app's alone is judged as before. (A failed call raises, so no merge goes in.)"""
    if not red & browser:
        return red
    flaky: int | None = flaky_browser_run()
    return red if flaky is None else red - {flaky}


def report_browser_ids(report: str) -> frozenset[int]:
    """The runs a report of the issue links on its ``- browser.yml:`` lines (:func:`report_body`)."""
    return frozenset(
        found for line in report.splitlines() if line.startswith(f"- {BROWSER}:") for found in run_ids(line)
    )


def red_now() -> frozenset[int]:
    """The runs that make main red on macOS now, empty while it is not (scripts/merge_pr.py, item 2100).

    Main's newest commit decides when its runs are finished: red, its failed runs (but the browser suite's run when its
    red is only flaky tests, :func:`flaky_browser_run`, item 2477); green, none. While they are still to
    come, the last verdict stands: the issue "main is red on macOS" open means the last one was red, and its runs are
    those its latest report links (an earlier red's runs are not red now). An open issue whose latest report links no
    run cannot be told, and raises."""
    sha: str = _main_sha()
    runs: list[Run] = _runs(sha, None)
    said: Verdict = verdict(runs)
    if said == "red":
        # A browser suite's red that is only tests another attempt at the commit passed holds no merge (item 2477); the
        # gate's and the iPhone app's reds still stand.
        browser: frozenset[int] = frozenset(
            found for run in runs if run.workflow == BROWSER for found in run_ids(run.url)
        )
        return _without_flaky_browser(red_run_ids(runs), browser)
    if said == "green":
        return frozenset()
    issue: int | None = _open_issue()
    if issue is None:
        return frozenset()
    report: str = _latest_report(issue)
    linked: frozenset[int] = run_ids(report)
    if not linked:
        raise RuntimeError(
            f"the issue {issue} ({ISSUE_TITLE}) is open and its latest report links no run: read it, and close it or "
            "fix main"
        )
    # While the new commit's runs come, a flaky browser red the report links holds no merge either (item 2477).
    # A run the report links that was cancelled before any job began says nothing of the commit (item 2500).
    standing: frozenset[int] = frozenset(found for found in linked if not _cancelled(found))
    return _without_flaky_browser(standing, report_browser_ids(report))


def main(arguments: list[str]) -> int:
    if arguments == ["browser-red"]:
        red: str = red_browser_sha(_listed_runs(BROWSER, ""))
        if red:
            print(red)
        return 0
    if not arguments or arguments[0] not in ("check", "report"):
        raise SystemExit(
            "usage: main_macos_green.py check [--sha SHA] | report --sha SHA --this-run RUN_ID | browser-red"
        )
    sha: str = arguments[arguments.index("--sha") + 1] if "--sha" in arguments else _main_sha()
    current: str | None = arguments[arguments.index("--this-run") + 1] if "--this-run" in arguments else None
    runs: list[Run] = _runs(sha, current)
    said: Verdict = verdict(runs)
    for run in runs:
        print(f"{run.workflow}: {run.status} {run.conclusion} {run.url}")
    print(f"main {sha} on macOS: {said}")
    browser_red: bool = any(run.workflow == BROWSER and run.conclusion not in GREEN for run in runs)
    # Said by ``check`` of main's newest commit only: ``report`` files the issue first and judges its own run.
    if arguments == ["check"] and said == "red" and browser_red and flaky_browser_run() is not None:
        print("browser.yml failed only on tests another attempt at the commit passed: merges are not held by it")
    if arguments[0] == "report":
        _report(sha, said, runs)
        return 0
    return {"green": 0, "red": 1, "pending": 2}[said]


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
