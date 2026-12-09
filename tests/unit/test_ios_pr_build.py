"""A native PR compiles early without spending a night or touching its release verdict."""

import re
from fnmatch import fnmatchcase
from pathlib import Path

import yaml


def _workflow() -> dict:
    path = Path(__file__).resolve().parents[2] / ".github/workflows/ios.yml"
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def test_a_native_pull_request_is_selected_without_waking_other_pulls() -> None:
    workflow = _workflow()
    # PyYAML's YAML 1.1 parser treats the unquoted event key as a boolean.
    event = workflow[True]["pull_request"]
    assert event["branches"] == ["main"]
    assert set(event["types"]) == {"opened", "synchronize", "reopened", "ready_for_review", "converted_to_draft"}
    assert "pull_request_target" not in workflow[True]

    def selected(path: str) -> bool:
        included = False
        for pattern in event["paths"]:
            if fnmatchcase(path, pattern.removeprefix("!")):
                included = not pattern.startswith("!")
        return included

    for native in (
        "ios/Next/Components/ChatHero.swift",
        "ios/DotEngine/Package.swift",
        "ios/Next/Resources/Localizable.xcstrings",
        "ios/NextLiveActivity/Info.plist",
        "ios/NextShare/DotNextShare.entitlements",
        "ios/project.yml",
        "scripts/ios_chat_shards.py",
        ".github/workflows/ios.yml",
    ):
        assert selected(native), native
    for other in (
        "ios/README.md",
        "ios/Next/README.md",
        "docs/development.md",
        "src/dotagent/server/static/js/main.js",
    ):
        assert not selected(other), other


def test_a_native_pull_request_is_compile_only_and_has_no_privileged_steps() -> None:
    workflow = _workflow()
    jobs = workflow["jobs"]
    assert workflow["permissions"] == {"contents": "read"}
    build = jobs["build"]
    assert build["runs-on"] == "macos-26"
    assert not ({"permissions", "environment", "secrets"} & set(build))
    steps = build["steps"]
    checkout = steps[0]
    assert checkout["with"]["persist-credentials"] is False
    assert "ref" not in checkout["with"]  # Compile the PR merge result, not a separately supplied commit.
    for step in steps:
        if "uses" in step:
            assert re.search(r"@[a-f0-9]{40}$", step["uses"])
        assert "secrets." not in str(step)
        assert "${{" not in step.get("run", "")
    assert "xcodebuild build-for-testing" in next(
        step["run"] for step in steps if "build-for-testing" in step.get("run", "")
    )
    assert any(step.get("name") == "String Catalog" for step in steps)
    artifact_steps = [
        step
        for step in steps
        if step.get("name") == "Keep the build for the tests" or "upload-artifact" in step.get("uses", "")
    ]
    assert len(artifact_steps) == 2
    assert all(step["if"] == "${{ github.event_name != 'pull_request' }}" for step in artifact_steps)
    assert jobs["main-health"]["if"] == (
        "${{ always() && github.event_name != 'pull_request' && github.ref == 'refs/heads/main' }}"
    )
    assert "github.ref" in workflow["concurrency"]["group"]
    assert "'whole' || 'short'" in workflow["concurrency"]["group"]
    assert "github.ref != 'refs/heads/main'" in workflow["concurrency"]["cancel-in-progress"]
