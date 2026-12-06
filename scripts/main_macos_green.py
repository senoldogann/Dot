"""Whether main's newest commit has passed its gate, and the issues that say when main is red (item 1899).

Only the gate blocks (the owner's decision of 2026-12-06, which replaced "a red main freezes all merges" of
2026-12-02): over 2026-12-01..06 the gate passed 47 of its 52 finished runs on main while ios.yml passed 19 of 52 and
browser.yml 8 of 36, and nearly all of those reds were flaky UI tests that held every merge for hours. So:

- the gate's run of main (gate.yml's ``ci``: the Linux checks, the macOS unit and smoke tests, the browser parts the
  push's files can affect) holds merges while it is red (:func:`red_now`, read by scripts/merge_pr.py) and keeps the
  issue "main is red on macOS";
- a red run of ios.yml or browser.yml on main holds nothing: it opens, or tells again, one fix item of its own, the
  issue "<workflow> is red on main" labelled :data:`SUITE_LABEL`, naming each failing test and the run, and closes it
  when a later run of that suite on main passes (:func:`_report_suite`). A flaky test is quarantined
  (scripts/quarantine.py), so it no longer turns its job red.

The commands:

- ``check``: what to read before updating the owner's Dot (docs/development.md). It prints each workflow's run and,
  for a red UI suite, a line naming its failed jobs and its fix item, then the verdict ``main <sha> on macOS:
  green|red|pending``, which is the gate's alone (:func:`deploy_verdict`), and exits 0, 1 or 2 by it. The deploy
  needs the gate green and is not held by the UI suites: the gate's run already holds the browser parts the push can
  affect, a quarantined failure no longer reddens a suite and every other red opens its fix item at the top of the
  TODO, and ios.yml tests the iPhone app, which a pull of the owner's checkout does not ship (TestFlight does).
- ``browser-red``: prints the commit of the browser suite's run that speaks for main when that run failed, and nothing
  when it passed or there is none. gate.yml's run of a push to main starts the suite again when it prints a commit and
  the files changed since can affect the browser tests, so a fix clears a red night without a run by hand.
- ``report``: the last job of each macOS workflow on main runs it (``--this-run``: its own run, not finished while it
  runs, is read from its other jobs). The gate's red opens the issue "main is red on macOS", or adds a comment to the
  open one, with the jobs that failed, and its green closes it; an iPhone or browser run keeps its own fix item.

The runs ``check`` reads are the newest run of ``gate.yml`` on main for the commit (the push's own or a run by hand's),
the newest run of ``ios.yml`` for a push to main, whatever its commit (it runs only for a push that changed ``ios/``),
and the newest finished run of ``browser.yml`` on main (item 1936: the whole suite each night, or by hand). A browser
run still going is not waited for, and one cancelled says nothing. A commit with no gate run yet is pending: a newer
push to main cancels main's run of the gate, or of ios.yml's push runs, still going or waiting (gate.yml, ios.yml), so
the newest commit's run is the one that comes. A run of either so cancelled, each of its jobs that did not pass
cancelled (its summary job aside, :func:`only_cancelled`) and a newer run of its group on main (a push or a run by hand,
never a pull request's) made after it and by the time its jobs were cancelled (:func:`replaced`), says nothing of its
commit (:func:`says_nothing`): it is passed over as if it had not run, by ``check``, by ``report`` (its own run's report
included, which then leaves the issue as it is) and by :func:`red_now`.

Stdlib only, as the job that runs it installs nothing; GitHub is asked through ``gh``.
"""

import importlib.util
import json
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Literal

ISSUE_TITLE: str = "main is red on macOS"
GATE: str = "gate.yml"
IOS: str = "ios.yml"
BROWSER: str = "browser.yml"
WORKFLOWS: tuple[str, ...] = (GATE, IOS, BROWSER)
# The suites whose red on main holds no merge and no deploy, each keeping a fix item of its own.
UI_SUITES: tuple[str, ...] = (IOS, BROWSER)
SUITE_LABEL: str = "flaky-or-red-suite"
SUITE_LABEL_SAYS: str = "A UI suite is red on main: fix or quarantine the test (scripts/quarantine.py)"
GREEN: frozenset[str] = frozenset({"success", "skipped"})
# The job of each macOS workflow that runs ``report`` (gate.yml, ios.yml): its own run is read from its other jobs.
REPORT_JOB: str = "main-health"
_RUN_LINK: re.Pattern[str] = re.compile(r"/actions/runs/(\d+)")

Verdict = Literal["green", "red", "pending"]


def _sibling(name: str) -> ModuleType:
    """The script ``name`` beside this one, loaded by its path, as this one is run by its path and tests load it so."""
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(f"{name}.py"))
    if spec is None or spec.loader is None:
        raise ImportError(f"scripts/{name}.py cannot be loaded")
    module: ModuleType = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


quarantine: ModuleType = _sibling("quarantine")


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


def deploy_verdict(runs: list[Run]) -> Verdict:
    """Whether the owner's Dot may be updated to the commit of ``runs``: the gate's verdict alone (the module's
    docstring says why the UI suites are reported, not required)."""
    return verdict([run for run in runs if run.workflow == GATE])


def report_body(sha: str, runs: list[Run]) -> str:
    """The issue's words for a red commit: each run that failed and its failed jobs."""
    lines: list[str] = [f"main's commit {sha} failed the gate:", ""]
    for run in runs:
        if run.status == "completed" and run.conclusion not in GREEN:
            jobs: str = ", ".join(run.failed_jobs) or "no job named"
            lines.append(f"- {run.workflow}: {run.conclusion} ({jobs}) {run.url}")
    lines += [
        "",
        "Fix main before anything else is merged (only a pull request with a `Fixes-main-red:` line naming this run "
        "goes in); the owner's Dot is not updated until the gate is green.",
    ]
    return "\n".join(lines)


def run_ids(text: str) -> frozenset[int]:
    """The ids of the runs whose pages ``text`` links (``.../actions/runs/<id>``)."""
    return frozenset(int(found) for found in _RUN_LINK.findall(text))


def red_run_ids(runs: list[Run]) -> frozenset[int]:
    """The ids of the finished runs of ``runs`` that did not pass."""
    return frozenset(
        found for run in runs if run.status == "completed" and run.conclusion not in GREEN for found in run_ids(run.url)
    )


def failed_tests(log: str) -> frozenset[str]:
    """The tests a pytest log says failed or errored (its ``FAILED`` and ``ERROR tests/...`` lines), without colours."""
    return quarantine.pytest_failures(log)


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


def newest(workflow: str, runs: list[dict[str, object]]) -> dict[str, object] | None:
    """The run of ``workflow`` that speaks for main, of those GitHub listed (``None`` when none does). The newest for
    the gate and ios.yml; for the browser suite the newest finished and not cancelled."""
    if workflow == BROWSER:
        runs = [run for run in runs if run.get("status") == "completed" and run.get("conclusion") != "cancelled"]
    return max(runs, key=lambda r: str(r.get("created_at", ""))) if runs else None


def red_browser_sha(runs: list[dict[str, object]]) -> str:
    """The commit of the browser suite's run that speaks for main (:func:`newest`) when it failed; "" when it passed or
    none was listed."""
    chosen: dict[str, object] | None = newest(BROWSER, runs)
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


def _runs(sha: str) -> list[Run]:
    """The run of each workflow that speaks for main's commit ``sha`` (:func:`query`, :func:`newest`), but one that
    says nothing of its commit (:func:`says_nothing`)."""
    found: list[Run] = []
    for workflow in WORKFLOWS:
        chosen: dict[str, object] | None = newest(workflow, _listed_runs(workflow, sha))
        if chosen is None:
            continue
        url: str = str(chosen.get("html_url", ""))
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


def _job_log(job_id: object) -> str:
    """The log of the job ``job_id``; "" when GitHub does not give it (gone, or a runner that left none), so the job
    is named in the report as one that failed with no test named."""
    try:
        return _gh(["api", "--allow-escape-sequences", f"repos/{{owner}}/{{repo}}/actions/jobs/{job_id}/logs"])
    except RuntimeError as error:
        print(f"the log of job {job_id} could not be read: {error}", file=sys.stderr)
        return ""


def suite_failures(workflow: str, log: str) -> frozenset[str]:
    """The tests a failed job's ``log`` of the UI suite ``workflow`` names: pytest's for the browser suite, the XCTests
    whose last try failed for the iPhone app (scripts/quarantine.py reads both)."""
    return quarantine.xctest_failures(log) if workflow == IOS else quarantine.pytest_failures(log)


def suite_issue_title(workflow: str) -> str:
    """The title of the one fix item a UI suite's red on main keeps open (:func:`_report_suite`)."""
    return f"{workflow} is red on main"


def suite_body(run: Run, sha: str, tests: dict[str, frozenset[str]], quarantined: frozenset[str]) -> str:
    """The fix item's words for a red run of a UI suite: its run, each failed job and the tests it names (``tests``,
    by job; one marked when it is already ``quarantined``, its job red for another test), and what to do."""
    lines: list[str] = [f"{run.workflow} failed on main at {sha}: {run.url}", ""]
    for job in run.failed_jobs:
        named: frozenset[str] = tests.get(job, frozenset())
        if not named:
            lines.append(f"- {job}: failed, no test named (it broke before or around its tests; read its log)")
            continue
        for test in sorted(named):
            lines.append(f"- {job}: `{test}`{' (quarantined)' if test in quarantined else ''}")
    lines += [
        "",
        f"Only the gate blocks merges (the owner's decision of 2026-12-06): a red {run.workflow} on main holds neither "
        "merges nor the owner's deploy, and this item is how it is seen. Put it at the top of the TODO: fix the test "
        "at its root, or, when it failed and then passed on a rerun of the same commit, quarantine it with "
        "`scripts/quarantine.py add` (tests/quarantine.toml says the rules). It closes when a later run of "
        f"{run.workflow} on main passes.",
    ]
    return "\n".join(lines)


def _open_issue(title: str) -> int | None:
    listed: object = json.loads(
        _gh(["issue", "list", "--state", "open", "--search", f'in:title "{title}"', "--json", "number,title"])
    )
    if not isinstance(listed, list):
        raise RuntimeError(f"the open issues came back as {listed!r}")
    numbers: list[int] = [
        int(issue["number"]) for issue in listed if isinstance(issue, dict) and issue.get("title") == title
    ]
    return min(numbers) if numbers else None


def _report(sha: str, said: Verdict, runs: list[Run]) -> None:
    """The issue "main is red on macOS" for the gate's verdict ``said`` on ``sha``: opened, or told again, when red;
    closed when green; left while pending."""
    issue: int | None = _open_issue(ISSUE_TITLE)
    if said == "red":
        body: str = report_body(sha, runs)
        if issue is None:
            _gh(["issue", "create", "--title", ISSUE_TITLE, "--body", body])
        else:
            _gh(["issue", "comment", str(issue), "--body", body])
    elif said == "green" and issue is not None:
        _gh(["issue", "close", str(issue), "--comment", f"main's commit {sha} passed the gate."])


def _report_suite(sha: str, run: Run, jobs: list[dict[str, object]], partial: bool) -> None:
    """The fix item of a UI suite's ``run`` on main (labelled :data:`SUITE_LABEL`): opened, or told again, when it
    failed, naming each failed job's tests from its log; closed when it passed, but not by a ``partial`` run (an iPhone
    push's short set, which does not rerun what a night's whole run found red); left while it is not finished."""
    title: str = suite_issue_title(run.workflow)
    issue: int | None = _open_issue(title)
    if run.status != "completed":
        return
    if run.conclusion in GREEN:
        if issue is not None and not partial:
            _gh(["issue", "close", str(issue), "--comment", f"{run.workflow} passed on main at {sha}: {run.url}"])
        return
    tests: dict[str, frozenset[str]] = {
        str(job.get("name")): suite_failures(run.workflow, _job_log(job.get("id")))
        for job in jobs
        if job.get("conclusion") == "failure" and str(job.get("name")) in run.failed_jobs
    }
    listed: frozenset[str] = frozenset(entry.id for entry in quarantine.load(quarantine.LIST.read_text()))
    body: str = suite_body(run, sha, tests, listed)
    if issue is None:
        _gh(["label", "create", SUITE_LABEL, "--force", "--color", "d93f0b", "--description", SUITE_LABEL_SAYS])
        _gh(["issue", "create", "--title", title, "--label", SUITE_LABEL, "--body", body])
    else:
        _gh(["issue", "comment", str(issue), "--body", body])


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
    """Whether the run ``run_id``, linked by the issue's report, holds no merge: it is no run of the gate (a report
    from before only the gate blocked links the UI suites' runs too), or it says nothing of its commit
    (:func:`says_nothing`)."""
    run: object = json.loads(_gh(["api", f"repos/{{owner}}/{{repo}}/actions/runs/{run_id}"]))
    if not isinstance(run, dict):
        raise RuntimeError(f"the run {run_id} came back as {run!r}")
    workflow: str = str(run.get("path", "")).rsplit("/", 1)[-1]
    return workflow != GATE or says_nothing(workflow, run, _jobs(str(run_id)))


def _gate_red(sha: str, runs: list[Run]) -> frozenset[int]:
    """The gate's runs that make main red now, given main's newest commit ``sha`` and its ``runs``: its finished red
    run; none once it passed; and while it is still to come, those the open issue's latest report links (but a run
    that holds no merge, :func:`_cancelled`). An open issue whose latest report links no run cannot be told, and
    raises."""
    gate: list[Run] = [run for run in runs if run.workflow == GATE]
    said: Verdict = verdict(gate)
    if said == "red":
        return red_run_ids(gate)
    if said == "green":
        return frozenset()
    issue: int | None = _open_issue(ISSUE_TITLE)
    if issue is None:
        return frozenset()
    report: str = _latest_report(issue)
    linked: frozenset[int] = run_ids(report)
    if not linked:
        raise RuntimeError(
            f"the issue {issue} ({ISSUE_TITLE}) is open and its latest report links no run: read it, and close it or "
            "fix main"
        )
    return frozenset(found for found in linked if not _cancelled(found))


def red_now() -> frozenset[int]:
    """The runs of the gate that make main red now, empty while it is not: what holds merges (scripts/merge_pr.py,
    item 2100). Only the gate blocks (the owner's decision of 2026-12-06): a red iPhone or browser run opens its own
    fix item instead (:func:`_report_suite`)."""
    sha: str = _main_sha()
    return _gate_red(sha, _runs(sha))


def _this_run(current: str) -> tuple[str, Run, list[dict[str, object]], bool] | None:
    """The workflow, the run, its jobs and whether it is partial (an iPhone push's short set: ios.yml's whole runs are
    the night's and by hand) of the run ``current`` whose report job asks; ``None`` when it was cancelled for a newer
    run of main and says nothing of its commit."""
    listed: object = json.loads(_gh(["api", f"repos/{{owner}}/{{repo}}/actions/runs/{current}"]))
    if not isinstance(listed, dict):
        raise RuntimeError(f"the run {current} came back as {listed!r}")
    workflow: str = str(listed.get("path", "")).rsplit("/", 1)[-1]
    jobs: list[dict[str, object]] = _jobs(current)
    if only_cancelled(workflow, jobs) and _replaced(workflow, listed, jobs):
        print(f"{workflow}: this run was cancelled for a newer run of main; it says nothing", file=sys.stderr)
        return None
    partial: bool = workflow == IOS and listed.get("event") == "push"
    return workflow, this_run(workflow, str(listed.get("html_url", "")), jobs), jobs, partial


def report(sha: str, current: str) -> None:
    """The report job of the run ``current`` at ``sha``: the gate's keeps the issue "main is red on macOS", which holds
    merges; the iPhone app's and the browser suite's each keep their own fix item, which holds nothing."""
    found: tuple[str, Run, list[dict[str, object]], bool] | None = _this_run(current)
    if found is None:
        return
    workflow, run, jobs, partial = found
    print(f"{workflow}: {run.status} {run.conclusion} {run.url}")
    if workflow == GATE:
        _report(sha, verdict([run]), [run])
    else:
        _report_suite(sha, run, jobs, partial)


def main(arguments: list[str]) -> int:
    if arguments == ["browser-red"]:
        red: str = red_browser_sha(_listed_runs(BROWSER, ""))
        if red:
            print(red)
        return 0
    if arguments[:1] == ["report"] and "--sha" in arguments and "--this-run" in arguments:
        report(arguments[arguments.index("--sha") + 1], arguments[arguments.index("--this-run") + 1])
        return 0
    if arguments[:1] != ["check"]:
        raise SystemExit(
            "usage: main_macos_green.py check [--sha SHA] | report --sha SHA --this-run RUN_ID | browser-red"
        )
    sha: str = arguments[arguments.index("--sha") + 1] if "--sha" in arguments else _main_sha()
    runs: list[Run] = _runs(sha)
    for run in runs:
        print(f"{run.workflow}: {run.status} {run.conclusion} {run.url}")
    for run in runs:
        if run.workflow in UI_SUITES and run.status == "completed" and run.conclusion not in GREEN:
            print(
                f"{run.workflow} is red ({', '.join(run.failed_jobs) or 'no job named'}): its issue "
                f'"{suite_issue_title(run.workflow)}" names the tests; it holds neither merges nor the deploy'
            )
    said: Verdict = deploy_verdict(runs)
    print(f"main {sha} on macOS: {said}")
    return {"green": 0, "red": 1, "pending": 2}[said]


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
