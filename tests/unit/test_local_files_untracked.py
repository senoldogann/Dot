"""The owner's local files are never committed (item 2592).

`PLAN.md` (the working notes of a change), `reports/` (what audits and measurements wrote) and `config.toml` (the
owner's own configuration) stay on the Mac they were written on. `.gitignore` keeps them out of `git add`, but
`git add -f` gets past it, and a commit of them publishes the owner's notes and settings: this fails the gate for a
tree that tracks any of them, and `scripts/local_files.py` for a branch any commit of which adds one, as the gate's
`guards` job and the pre-push hook run it.
"""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("local_files", ROOT / "scripts" / "local_files.py")
    assert spec is not None and spec.loader is not None
    module: ModuleType = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


local_files = _load()
LOCAL_ONLY: tuple[str, ...] = local_files.LOCAL_ONLY


def tracked_local_files(root: Path) -> list[str]:
    """The files of `LOCAL_ONLY` that git tracks in `root`."""
    out = subprocess.run(
        ["git", "ls-files", "--", *LOCAL_ONLY], cwd=root, check=True, capture_output=True, text=True
    ).stdout
    return out.splitlines()


def test_the_owners_local_files_are_not_tracked() -> None:
    assert tracked_local_files(ROOT) == [], "PLAN.md, reports/ and config.toml stay local: git rm --cached them"


def test_a_tree_that_tracks_them_is_found(tmp_path: Path) -> None:
    environment = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull}

    def run(*arguments: str) -> None:
        subprocess.run(["git", *arguments], cwd=tmp_path, check=True, capture_output=True, env=environment)

    run("init", "-q", "-b", "main")
    (tmp_path / ".gitignore").write_text("PLAN.md\nreports/\nconfig.toml\n")
    (tmp_path / "PLAN.md").write_text("notes\n")
    (tmp_path / "reports").mkdir()
    (tmp_path / "reports" / "audit.md").write_text("findings\n")
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "config.toml").write_text("an example, not the owner's\n")
    run("add", "-A")
    assert tracked_local_files(tmp_path) == []
    run("add", "-f", "PLAN.md", "reports/audit.md")
    assert tracked_local_files(tmp_path) == ["PLAN.md", "reports/audit.md"]


def test_a_branch_whose_commit_added_one_and_deleted_it_later_is_found(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    environment = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull}

    def run(*arguments: str) -> None:
        subprocess.run(["git", *arguments], cwd=tmp_path, check=True, capture_output=True, env=environment)

    run("init", "-q", "-b", "main")
    run("config", "user.email", "dot@example.com")
    run("config", "user.name", "Dot")
    (tmp_path / ".gitignore").write_text("PLAN.md\nreports/\nconfig.toml\n")
    run("add", "-A")
    run("commit", "-q", "-m", "A start")
    run("checkout", "-q", "-b", "feature")
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "config.toml").write_text("an example, not the owner's\n")
    run("add", "-f", "docs/config.toml")
    run("commit", "-q", "-m", "Item 1: an example")
    monkeypatch.chdir(tmp_path)
    assert local_files.main(["check", "--base", "main", "--head", "HEAD"]) == 0

    (tmp_path / "reports").mkdir()
    (tmp_path / "reports" / "audit.md").write_text("findings\n")
    run("add", "-f", "reports/audit.md")
    run("commit", "-q", "-m", "Item 1: the notes")
    run("rm", "-q", "--cached", "reports/audit.md")
    run("commit", "-q", "-m", "Item 1: the notes gone again")
    assert tracked_local_files(tmp_path) == []
    found = local_files.added_local_files(local_files.branch_log("main", "HEAD"))
    assert len(found) == 1
    assert "reports/audit.md" in found[0] and "Item 1: the notes" in found[0]
    assert local_files.main(["check", "--base", "main", "--head", "HEAD"]) == 1


def test_a_merge_that_added_one_removed_by_the_next_commit_is_found(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A path filter on git log simplifies history and drops a merge's own changes: the merge's add must still be seen.
    environment = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull}

    def run(*arguments: str) -> None:
        subprocess.run(["git", *arguments], cwd=tmp_path, check=True, capture_output=True, env=environment)

    run("init", "-q", "-b", "main")
    run("config", "user.email", "dot@example.com")
    run("config", "user.name", "Dot")
    (tmp_path / ".gitignore").write_text("PLAN.md\nreports/\nconfig.toml\n")
    run("add", "-A")
    run("commit", "-q", "-m", "A start")
    run("checkout", "-q", "-b", "side")
    (tmp_path / "side.txt").write_text("side\n")
    run("add", "side.txt")
    run("commit", "-q", "-m", "Item 1: a side change")
    run("checkout", "-q", "-b", "feature", "main")
    (tmp_path / "feature.txt").write_text("feature\n")
    run("add", "feature.txt")
    run("commit", "-q", "-m", "Item 1: a change")
    run("merge", "-q", "--no-ff", "--no-commit", "side")
    (tmp_path / "reports").mkdir()
    (tmp_path / "reports" / "x.md").write_text("findings\n")
    run("add", "-f", "reports/x.md")
    run("commit", "-q", "-m", "Merge side")
    run("rm", "-q", "--cached", "reports/x.md")
    run("commit", "-q", "-m", "Item 1: the report gone again")
    assert tracked_local_files(tmp_path) == []
    monkeypatch.chdir(tmp_path)
    found = local_files.added_local_files(local_files.branch_log("main", "HEAD"))
    assert len(found) == 1
    assert "Merge side" in found[0] and "reports/x.md" in found[0]
    assert local_files.main(["check", "--base", "main", "--head", "HEAD"]) == 1


def test_only_the_owners_local_files_are_local() -> None:
    assert [local_files.is_local(path) for path in ("PLAN.md", "config.toml", "reports/a.md", "reports/b/c.json")] == [
        True,
        True,
        True,
        True,
    ]
    assert not any(local_files.is_local(path) for path in ("docs/config.toml", "docs/PLAN.md", "reportsx/a.md", "a.md"))


def test_a_name_git_would_quote_is_found(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Without -z, git prints `reports/é.md` as "reports/\303\251.md", which no longer starts with reports/.
    environment = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull}

    def run(*arguments: str) -> None:
        subprocess.run(["git", *arguments], cwd=tmp_path, check=True, capture_output=True, env=environment)

    run("init", "-q", "-b", "main")
    run("config", "user.email", "dot@example.com")
    run("config", "user.name", "Dot")
    (tmp_path / ".gitignore").write_text("PLAN.md\nreports/\nconfig.toml\n")
    run("add", "-A")
    run("commit", "-q", "-m", "A start")
    run("checkout", "-q", "-b", "feature")
    (tmp_path / "reports").mkdir()
    (tmp_path / "reports" / "é.md").write_text("findings\n")
    (tmp_path / "reports" / 'a"b.md').write_text("more\n")
    run("add", "-f", "reports")
    run("commit", "-q", "-m", "Item 1: the notes")
    run("rm", "-q", "-r", "--cached", "reports")
    run("commit", "-q", "-m", "Item 1: the notes gone again")
    monkeypatch.chdir(tmp_path)
    found = local_files.added_local_files(local_files.branch_log("main", "HEAD"))
    assert sorted(line.split("\n adds ")[1].split(",")[0] for line in found) == ['reports/a"b.md', "reports/é.md"]
    assert local_files.main(["check", "--base", "main", "--head", "HEAD"]) == 1


def test_a_report_whose_name_is_not_utf8_is_found_and_its_bytes_are_not_shown(tmp_path: Path) -> None:
    # The names go in through the index: macOS's file systems refuse a name that is not UTF-8, while git keeps any.
    environment: dict[str, str] = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull}

    def run(arguments: list[str | bytes], given: bytes) -> bytes:
        return subprocess.run(
            ["git", *arguments], cwd=tmp_path, input=given, check=True, capture_output=True, env=environment
        ).stdout

    run(["init", "-q", "-b", "main"], b"")
    run(["config", "user.email", "dot@example.com"], b"")
    run(["config", "user.name", "Dot"], b"")
    run(["commit", "-q", "--allow-empty", "-m", "A start"], b"")
    blob: bytes = run(["hash-object", "-w", "--stdin"], b"private notes \x00\xff\xfe").strip()
    for name in (b"reports/\xff.md", b"PLAN.md"):
        run(["update-index", "--add", "--cacheinfo", b"100644," + blob + b"," + name], b"")
    run(["commit", "-q", "-m", "Add the owner's notes"], b"")
    checked: subprocess.CompletedProcess[bytes] = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "local_files.py"), "check", "--base", "main~1", "--head", "HEAD"],
        cwd=tmp_path,
        capture_output=True,
        env={**environment, "PYTHONIOENCODING": "utf-8:strict"},
        check=False,
    )
    assert checked.returncode == 1, checked.stderr
    assert b"adds reports/\\xff.md, the owner's local file" in checked.stderr
    assert b"adds PLAN.md, the owner's local file" in checked.stderr
    assert b"private notes" not in checked.stderr
