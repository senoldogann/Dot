"""scripts/dependabot_merge.py: which files Dependabot's pull request may change and still merge without a person
(dependabot-merge.yml, item 2554).

A patch or a minor bump of an action rewrites every workflow that names it. A workflow that publishes a release, the
workflow that merges, and a shared action every job runs with its own permissions are not a bump's to change: they wait
for a person (the review of 2026-11-19, CI-03).
"""

import importlib.util
from pathlib import Path
from types import ModuleType

import yaml

_ROOT: Path = Path(__file__).resolve().parents[2]


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("dependabot_merge", _ROOT / "scripts" / "dependabot_merge.py")
    assert spec is not None and spec.loader is not None
    module: ModuleType = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


dependabot = _load()


def test_a_release_workflow_waits_for_a_person() -> None:
    assert not dependabot.eligible(".github/workflows/release.yml")


def test_the_merge_workflow_itself_waits_for_a_person() -> None:
    assert not dependabot.eligible(".github/workflows/dependabot-merge.yml")


def test_a_shared_action_waits_for_a_person() -> None:
    for path in (".github/actions/prepare/action.yml", ".github/actions/another/action.yml"):
        assert not dependabot.eligible(path), path


def test_an_ordinary_test_workflow_bump_stays_eligible() -> None:
    for path in (
        ".github/workflows/browser.yml",
        ".github/workflows/gate.yml",
        ".github/workflows/ios.yml",
        ".github/workflows/zizmor.yml",
    ):
        assert dependabot.eligible(path), path


def test_the_locks_and_manifests_a_bump_writes_stay_eligible() -> None:
    for path in (
        "uv.lock",
        "package.json",
        "package-lock.json",
        "desktop/package.json",
        "desktop/package-lock.json",
        "desktop/src-tauri/Cargo.toml",
        "desktop/src-tauri/Cargo.lock",
        "desktop/src-tauri/rust-toolchain.toml",
    ):
        assert dependabot.eligible(path), path


def test_anything_else_waits_for_a_person() -> None:
    for path in ("pyproject.toml", "src/dotagent/server/app.py", "docs/development.md", ".github/actions"):
        assert not dependabot.eligible(path), path


def test_the_list_names_only_the_changes_that_wait() -> None:
    paths = ["uv.lock", ".github/workflows/release.yml", "desktop/package-lock.json", "pyproject.toml"]
    assert dependabot.ineligible(paths) == [".github/workflows/release.yml", "pyproject.toml"]


def test_a_list_that_may_merge_by_itself_has_no_reason_to_wait() -> None:
    assert dependabot.reason(["uv.lock", ".github/workflows/browser.yml"]) == ""
    assert "release.yml" in dependabot.reason([".github/workflows/release.yml"])
    assert "pyproject.toml" in dependabot.reason(["pyproject.toml"])


def test_the_merge_job_checks_main_out_and_asks_the_script_before_it_merges() -> None:
    """The eligibility is main's own copy, so a branch cannot loosen the check that decides its merge (item 2554)."""
    loaded: object = yaml.safe_load(
        (_ROOT / ".github" / "workflows" / "dependabot-merge.yml").read_text(encoding="utf-8")
    )
    assert isinstance(loaded, dict)
    jobs: object = loaded["jobs"]
    assert isinstance(jobs, dict)
    job: object = jobs["merge"]
    assert isinstance(job, dict)
    steps = job["steps"]
    assert isinstance(steps, list)
    checkout = [step for step in steps if str(step.get("uses", "")).startswith("actions/checkout@")]
    assert len(checkout) == 1
    assert checkout[0]["with"] == {"persist-credentials": False, "ref": "main", "fetch-depth": 1}
    script = "\n".join(str(step.get("run", "")) for step in steps)
    assert "python3 scripts/dependabot_merge.py" in script
    assert script.index("scripts/dependabot_merge.py") < script.index("gh pr merge")
