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
