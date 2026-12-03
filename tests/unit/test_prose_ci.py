"""scripts/prose_ci.py: which changed files of a pull request are prose alone (gate.yml's `prose` job, item 2553).

A change to Markdown alone runs no heavy job, as nothing the gate runs reads it. Some Markdown is read, though: a test
reads `REVIEW.md` and the pages it checks the sheets against, and a script of the gate reads its scorecard. A pull
request that changes one of those must run the gate, or the check that reads it is skipped exactly when its page
changes (the review of 2026-11-19, CI-01).
"""

import importlib.util
from pathlib import Path
from types import ModuleType

import yaml

_ROOT: Path = Path(__file__).resolve().parents[2]


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("prose_ci", _ROOT / "scripts" / "prose_ci.py")
    assert spec is not None and spec.loader is not None
    module: ModuleType = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


prose_ci = _load()


def test_review_md_alone_is_not_prose() -> None:
    """tests/unit/test_review_rules.py reads REVIEW.md and holds it to the tests it names, so a pull request that
    renames a test it lists must run that test (CI-01)."""
    assert not prose_ci.prose_only(["REVIEW.md"])
    assert not prose_ci.is_prose("REVIEW.md")


def test_a_plain_docs_page_alone_is_prose() -> None:
    assert prose_ci.prose_only(["docs/safety.md"])
    assert prose_ci.is_prose("docs/safety.md")


def test_every_markdown_file_a_test_or_a_script_of_the_gate_reads_is_not_prose() -> None:
    for path in sorted(prose_ci.READ_BY_THE_GATE):
        assert (_ROOT / path).is_file(), f"{path} is not in the repository"
        assert not prose_ci.is_prose(path), path


def test_one_read_file_beside_prose_runs_the_gate() -> None:
    assert not prose_ci.prose_only(["docs/safety.md", "docs/daemon.md"])
    assert not prose_ci.prose_only(["README.md", "REVIEW.md"])


def test_code_is_not_prose_and_neither_is_markdown_in_a_folder_nothing_reads() -> None:
    assert not prose_ci.prose_only(["src/dotagent/server/app.py"])
    assert not prose_ci.prose_only(["src/dotagent/skills/builtin/captcha/SKILL.md"])


def test_the_rest_of_the_markdown_is_prose() -> None:
    assert prose_ci.prose_only(["README.md", "CHANGELOG.md", "docs/safety.md", ".github/ISSUE_TEMPLATE/bug.md"])
    assert prose_ci.prose_only([".github/pull_request_template.md"])


def test_no_file_at_all_is_prose() -> None:
    assert prose_ci.prose_only([])


def test_the_prose_job_asks_the_script_and_counts_an_answer_it_cannot_read_as_not_prose() -> None:
    loaded: object = yaml.safe_load((_ROOT / ".github" / "workflows" / "gate.yml").read_text(encoding="utf-8"))
    assert isinstance(loaded, dict)
    jobs: object = loaded["jobs"]
    assert isinstance(jobs, dict)
    job: object = jobs["prose"]
    assert isinstance(job, dict)
    steps: object = job["steps"]
    assert isinstance(steps, list)
    run = "\n".join(str(step.get("run", "")) for step in steps)
    assert "python3 scripts/prose_ci.py" in run
    # The job starts at "not prose", so a classifier that fails, or answers nothing, runs the gate.
    assert run.index("decide false") < run.index("scripts/prose_ci.py")


def test_the_push_filters_markdown_is_the_list_of_files_a_test_or_a_script_reads() -> None:
    """The push filter spares the Markdown the classifier spares, so a page added to one and not the other cannot slip
    through: its re-included paths after `**` are exactly the files a test or a script of the gate reads (item 2553)."""
    loaded: object = yaml.safe_load((_ROOT / ".github" / "workflows" / "gate.yml").read_text(encoding="utf-8"))
    assert isinstance(loaded, dict)
    triggers: object = loaded[True]
    assert isinstance(triggers, dict)
    push: object = triggers["push"]
    assert isinstance(push, dict)
    paths: object = push["paths"]
    assert isinstance(paths, list)
    assert "!*.md" in paths and "!docs/**" in paths
    read: set[str] = {path for path in paths if not path.startswith("!") and path != "**"}
    assert read == set(prose_ci.READ_BY_THE_GATE)
