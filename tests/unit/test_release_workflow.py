"""The release publishes only what the gate passed again (item 457), the core of the browser tests with it (item
486): the publish job needs the tag's job and the gate's, keeps the environment the PyPI publisher names, and is the
only job with an identity token; the gate can be called, and its browser job runs there as on every change. Every
browser test runs at night and on demand. Read from the workflow files themselves, so an edit that drops one is caught
before a tag is pushed."""

import re
from pathlib import Path

import yaml

from dotagent.core.types import JsonObject

_WORKFLOWS: Path = Path(__file__).resolve().parents[2] / ".github" / "workflows"


def _workflow(name: str) -> JsonObject:
    loaded: object = yaml.safe_load((_WORKFLOWS / name).read_text(encoding="utf-8"))
    assert isinstance(loaded, dict), name
    return loaded


def test_nothing_is_published_unless_the_tag_the_gate_and_the_browser_tests_passed() -> None:
    release: JsonObject = _workflow("release.yml")
    # The workflow's own permissions read the code and nothing else, so no job takes an identity token from them.
    assert release["permissions"] == {"contents": "read"}
    jobs = release["jobs"]
    assert isinstance(jobs, dict)
    # A job's permissions are a list of what it may do, never all of it ("write-all").
    assert all(isinstance(job.get("permissions", {}), dict) for job in jobs.values() if isinstance(job, dict))
    publish = jobs["publish"]
    assert isinstance(publish, dict)
    assert set(publish["needs"]) == {"tag", "gate"}
    assert publish["environment"] == "pypi"
    assert jobs["gate"] == {"needs": "tag", "uses": "./.github/workflows/gate.yml"}
    # The gate the release calls runs the core of the browser tests, in its parts. The release starts from the push of
    # its tag, and the called gate sees that push as its own event: only main's ref is read by the `changes` job (item
    # 1886), so a release's decision is not made and every part runs. A pull request runs the browser parts its files
    # can affect (the owner's decision of 2026-12-06), and none when it changes prose alone.
    gate_jobs = _workflow("gate.yml")["jobs"]
    assert isinstance(gate_jobs, dict)
    browser_if = str(gate_jobs["browser"].get("if", ""))
    assert "needs.changes.result != 'success'" in browser_if
    assert "needs.changes.outputs.browser == 'true'" in browser_if
    assert "needs.prose.outputs.prose_only != 'true'" in browser_if
    changes_if = str(gate_jobs["changes"].get("if", ""))
    assert (
        "(github.event_name == 'pull_request' || github.event_name == 'push' && github.ref == 'refs/heads/main')"
        in changes_if
    )
    release_triggers = _workflow("release.yml")[True]
    assert isinstance(release_triggers, dict)
    assert release_triggers["push"] == {"tags": ["v*"]}
    assert [part["name"] for part in gate_jobs["browser"]["strategy"]["matrix"]["part"]] == [
        "pages",
        "phone 1",
        "phone 2",
    ]
    # The checks that do not import PyObjC run on Linux; the tests stay on macOS. `ci` is what a required check can
    # name, because a skipped browser part reports no check of its own.
    assert gate_jobs["checks"]["runs-on"] == "ubuntu-latest"
    assert gate_jobs["gate"]["runs-on"] == "macos-latest"
    assert gate_jobs["ci"]["runs-on"] == "ubuntu-latest"
    assert gate_jobs["ci"]["if"] == "always()"
    assert set(gate_jobs["ci"]["needs"]) == {
        "prose",
        "guards",
        "fast-lane",
        "checks",
        "gate",
        "smoke",
        "smoke-linux",
        "browser",
        "browser-rest",
        "desktop",
        "zizmor",
    }
    # The checks no model is asked for (item 2100) run on every pull request, prose alone included.
    assert gate_jobs["guards"]["if"] == "github.event_name == 'pull_request'"
    assert "needs" not in gate_jobs["guards"]
    assert not any("ruff " in str(step.get("run", "")) for step in gate_jobs["gate"]["steps"])
    assert any("ruff format" in str(step.get("run", "")) for step in gate_jobs["checks"]["steps"])
    assert any("npm run check" in str(step.get("run", "")) for step in gate_jobs["checks"]["steps"])
    # And both halves of the smoke tests (item 944), each on its own runner: never on a pull request (item 1886), and
    # on a push to main only when its files can affect them (`changes`, its python answer, scripts/python_ci.py); a
    # decision that failed or was not made runs them, so a release runs them. `checks` (Linux) still skips a pull
    # request that changes prose alone: the `prose` job tells it, and a required check that a path filter skips would
    # never be reported at all.
    prose_skip = (
        "${{ !cancelled() && (github.event_name != 'pull_request' || needs.prose.outputs.prose_only != 'true') }}"
    )
    python_skip = (
        "${{ !cancelled() && github.event_name != 'pull_request' && "
        "(needs.changes.result != 'success' || needs.changes.outputs.python == 'true') }}"
    )
    assert gate_jobs["smoke"]["if"] == python_skip
    # `checks` also stays out of the fast lane of a small fix of a red main (the owner's decision of 2026-12-06).
    assert gate_jobs["checks"]["if"] == (
        "${{ !cancelled() && (github.event_name != 'pull_request' || "
        "needs.prose.outputs.prose_only != 'true' && needs.fast-lane.outputs.fast != 'true') }}"
    )
    assert prose_skip != gate_jobs["checks"]["if"]
    assert gate_jobs["gate"]["if"] == python_skip
    assert gate_jobs["prose"]["if"] == "github.event_name == 'pull_request'"
    assert gate_jobs["prose"]["outputs"]["prose_only"] == "${{ steps.decide.outputs.prose_only }}"
    assert not _workflow("gate.yml")[True]["pull_request"]
    halves = [
        step
        for job in (gate_jobs["gate"], gate_jobs["smoke"])
        for step in job["steps"]
        if "--part " in str(step.get("run", ""))
    ]
    assert sorted(re.findall(r"--part (\S+)", str(step["run"]))[0] for step in halves) == ["1/2", "2/2"]
    assert all("if" not in step and "continue-on-error" not in step for step in halves)
    tokened: list[str] = [
        name
        for name, job in jobs.items()
        if isinstance(job, dict) and isinstance(job.get("permissions"), dict) and "id-token" in job["permissions"]
    ]
    assert tokened == ["publish"]
    steps = jobs["tag"]["steps"]
    assert any("merge-base --is-ancestor" in str(step.get("run", "")) for step in steps)
    # The remote-tracking branch by its full name, so that a tag called origin/main cannot stand for it.
    assert any("refs/remotes/origin/main" in str(step.get("run", "")) for step in steps)


def test_the_gate_can_be_called_and_runs_as_before_on_changes_and_on_main() -> None:
    # PyYAML reads the key ``on`` as True.
    triggers = _workflow("gate.yml")[True]
    assert isinstance(triggers, dict)
    assert "workflow_call" in triggers and "pull_request" in triggers and "push" in triggers
    browser = _workflow("browser.yml")[True]
    assert isinstance(browser, dict)
    assert set(browser) == {"workflow_dispatch", "schedule"}


def test_ci_waits_for_the_desktop_checks_and_zizmor_of_a_pull_request() -> None:
    # Item 1189: a pull request runs them from the gate, never from a path filter of their own, so that `ci`, which
    # main's protection requires and Dependabot's merges wait for (dependabot-merge.yml), is red when one of them is.
    gate_jobs = _workflow("gate.yml")["jobs"]
    assert isinstance(gate_jobs, dict)
    for job, output in (("desktop", "desktop"), ("zizmor", "workflows")):
        assert gate_jobs[job]["uses"] == f"$/.github/workflows/{job}.yml"
        condition = str(gate_jobs[job]["if"])
        assert "github.event_name == 'pull_request'" in condition
        assert "needs.changes.result != 'success'" in condition
        assert f"needs.changes.outputs.{output} == 'true'" in condition
        triggers = _workflow(f"{job}.yml")[True]
        assert isinstance(triggers, dict)
        assert "workflow_call" in triggers and "pull_request" not in triggers


def test_only_dependabots_patch_and_minor_pull_requests_merge_by_themselves() -> None:
    # Item 1190: a major version waits for a person; one merge at a time, after main's gate passed on main's head as it
    # is, and main's gate is started after it, which a merge made with the workflow's token would not start.
    merge = _workflow("dependabot-merge.yml")
    assert merge["permissions"] == {}
    jobs = merge["jobs"]
    label = jobs["label"]
    assert "github.event.pull_request.user.login == 'dependabot[bot]'" in str(label["if"])
    # An earlier head's mark goes first, read as it is now, so a head whose metadata cannot be read stays unmarked; one
    # on hold is not marked, and the merge passes it over.
    assert "--remove-label dependabot-merge" in str(label["steps"][0]["run"])
    assert "gh pr view" in str(label["steps"][0]["run"])
    marking = [step for step in label["steps"] if "--add-label dependabot-merge" in str(step.get("run", ""))]
    assert len(marking) == 1
    assert set(re.findall(r"version-update:semver-\w+", str(marking[0]["if"]))) == {
        "version-update:semver-patch",
        "version-update:semver-minor",
    }
    job = jobs["merge"]
    assert job["concurrency"] == {"group": "dependabot-merge", "cancel-in-progress": False}
    script = "\n".join(str(step.get("run", "")) for step in job["steps"])
    assert '.author.login == "app/dependabot"' in script and 'select(.name == "ci")' in script
    assert 'index("dependabot-hold") | not' in script and "steps.labels.outputs.hold == 'false'" in str(
        marking[0]["if"]
    )
    assert script.count("gh pr merge") == 1 and "--match-head-commit" in script and "--auto" not in script
    # Main's gate on main's head must have passed; one that waits or runs is let finish first.
    assert script.index('select(.name == "ci")') < script.index('gh api "repos/$GH_REPO/commits/main"')
    assert script.index('any(.[]; .status != "completed")') < script.index("gh pr merge")
    assert ".headSha != $head" in script
    # Only the locks and manifests merge alone: pyproject.toml's dependencies are under "Always needs a human", and a
    # privileged workflow or a shared action waits for a person too (scripts/dependabot_merge.py, whose list
    # tests/unit/test_dependabot_merge.py feeds a release workflow, the merge workflow and a shared action).
    assert "python3 scripts/dependabot_merge.py" in script
    assert script.index("scripts/dependabot_merge.py") < script.index("gh pr merge")
    assert "allowed=" not in script
    assert script.index("gh run list --workflow desktop.yml --branch main") < script.index("gh pr merge")
    assert script.index("gh pr merge") < script.rindex("gh workflow run gate.yml --ref main")
    # A warning of a retried call goes to stderr, out of the answer a caller reads into a variable.
    assert 'echo "::warning::gh failed (try $try): $*" >&2' in script
    for started in ("gate.yml", "desktop.yml"):
        triggers = _workflow(started)[True]
        assert isinstance(triggers, dict)
        assert "workflow_dispatch" in triggers


def test_linux_offline_smoke_shards_are_required_on_non_prose_pull_requests() -> None:
    gate = _workflow("gate.yml")
    jobs = gate["jobs"]
    assert isinstance(jobs, dict)
    linux = jobs["smoke-linux"]
    assert linux["runs-on"] == "ubuntu-latest"
    assert linux["needs"] == ["prose"]
    # Main's push runs them too (item 2714): the merged tip's portable smoke tests, now that its macOS part is the rest.
    assert linux["if"] == (
        "${{ !cancelled() && (github.event_name == 'pull_request' || github.event_name == 'push' && "
        "github.ref == 'refs/heads/main') && needs.prose.outputs.prose_only != 'true' }}"
    )
    assert "permissions" not in linux and gate["permissions"] == {"contents": "read"}
    assert linux["strategy"] == {"fail-fast": False, "matrix": {"part": ["1/3", "2/3", "3/3"]}}
    smoke_step = linux["steps"][-1]
    command = smoke_step["run"]
    assert smoke_step["env"] == {"PART": "${{ matrix.part }}"}
    assert "${{" not in command and '--part "$PART" --linux-smoke' in command
    assert '-m "not live and not browser and not internet and not desktop and not hosted"' in command
    assert "continue-on-error" not in linux and "continue-on-error" not in smoke_step
    aggregate = jobs["ci"]["steps"][0]
    assert aggregate["env"]["SMOKE_LINUX"] == "${{ needs.smoke-linux.result }}"
    assert "SMOKE_LINUX" in aggregate["run"].split("; do")[0]
