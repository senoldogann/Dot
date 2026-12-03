"""Items 2428 and 2430: the pull request reviewer's decisions, pure: which round a head is and what it reads, what of a
session's answer is posted, the ``dot/review`` status it comes to, the diff lines an inline comment may stand on, and
the read-only command of the session."""

from pathlib import Path

import pytest

from dotagent.core.errors import InvalidValueError
from dotagent.pr_review.diffs import commentable_lines
from dotagent.pr_review.findings import answer_of, mark_fixed, open_blocking, to_post, verdict
from dotagent.pr_review.job import Guarded, guarded
from dotagent.pr_review.model import (
    Finding,
    FindingTag,
    OpenPr,
    PostedFinding,
    PrRecord,
    ReviewState,
    RoundPlan,
    SessionAnswer,
    Verdict,
)
from dotagent.pr_review.rounds import plan_round
from dotagent.pr_review.session import review_argv
from dotagent.pr_review.state import new_record


def _finding(tag: FindingTag, path: str, title: str, security: bool, category: str) -> Finding:
    return Finding(tag=tag, security=security, category=category, path=path, line=3, title=title, body="Why and fix.")


def _record(rounds: int, head: str | None) -> PrRecord:
    return new_record(7).model_copy(update={"rounds": rounds, "reviewed_head": head})


def test_a_draft_and_a_reviewed_head_are_skipped_and_a_new_head_is_a_round() -> None:
    assert plan_round(OpenPr(number=7, head="a", draft=True), None, 3, 5).action == "skip"
    assert plan_round(OpenPr(number=7, head="a", draft=False), _record(1, "a"), 3, 5).reason == "no new commit"
    first: RoundPlan = plan_round(OpenPr(number=7, head="a", draft=False), None, 3, 5)
    assert (first.action, first.round, first.scope) == ("review", 1, "full")


def test_three_full_rounds_then_the_change_since_the_last_then_a_human() -> None:
    pr: OpenPr = OpenPr(number=7, head="new", draft=False)
    assert [plan_round(pr, _record(done, "old"), 3, 5).scope for done in (1, 2)] == ["full", "full"]
    fourth: RoundPlan = plan_round(pr, _record(3, "old"), 3, 5)
    assert (fourth.action, fourth.round, fourth.scope, fourth.since) == ("review", 4, "since_last", "old")
    fifth: RoundPlan = plan_round(pr, _record(4, "old"), 3, 5)
    assert (fifth.action, fifth.round) == ("needs_human", 5)
    assert fifth.reason.startswith("needs human")
    stopped: PrRecord = _record(4, "old").model_copy(update={"needs_human": True})
    later: RoundPlan = plan_round(OpenPr(number=7, head="newer", draft=False), stopped, 3, 5)
    assert (later.action, later.reason) == (
        "needs_human",
        "needs human: the review round cap was reached before this commit",
    )
    assert plan_round(OpenPr(number=7, head="old", draft=False), stopped, 3, 5).action == "skip"


def test_style_findings_and_findings_already_posted_are_not_posted() -> None:
    important: Finding = _finding("Important", "src/a.py", "Error swallowed", False, "correctness")
    style: Finding = _finding("Nit", "src/a.py", "Rename the variable", False, "style")
    old: Finding = _finding("Pre-existing", "src/b.py", "Loose  dict type", False, "design")
    posted: list[PostedFinding] = [
        PostedFinding(
            finding=old.model_copy(update={"title": "loose dict type"}),
            head="a",
            anchor="review",
            comment_id=None,
            fixed=True,
        )
    ]
    assert to_post([important, style, old], posted) == (important,)
    assert to_post([important, style, old], []) == (important, old)
    # A finding that blocks is posted whatever its category says; one still open from a round before is not again.
    mislabelled: Finding = _finding("Important", "src/a.py", "Token logged", True, "style")
    assert to_post([mislabelled], []) == (mislabelled,)
    still: list[PostedFinding] = [PostedFinding(finding=important, head="a", anchor="line", comment_id=5, fixed=False)]
    assert to_post([important], still) == ()
    assert to_post([important], [still[0].model_copy(update={"fixed": True})]) == (important,)


def test_success_is_not_written_on_a_head_another_open_pull_request_holds_at_failure() -> None:
    held: PrRecord = new_record(3).model_copy(update={"reviewed_head": "abc", "status": "failure", "needs_human": True})
    state: ReviewState = ReviewState(records={3: held, 7: new_record(7)})
    clean: Verdict = Verdict(state="success", description="No open Important or security finding")
    both: frozenset[int] = frozenset({3, 7})
    assert guarded(state, both, 7, "abc", clean) == Guarded(
        verdict=Verdict(state="failure", description="Pull request #3 holds this commit at failure"), held_by=3
    )
    assert guarded(state, both, 7, "def", clean) == Guarded(verdict=clean, held_by=None)
    assert guarded(state, both, 3, "abc", clean) == Guarded(verdict=clean, held_by=None)
    # A closed pull request holds nothing, nor one held at failure by the guard alone: no two lock each other.
    assert guarded(state, frozenset({7}), 7, "abc", clean) == Guarded(verdict=clean, held_by=None)
    by_guard: PrRecord = held.model_copy(update={"needs_human": False, "held_by": 7})
    assert guarded(ReviewState(records={3: by_guard}), both, 7, "abc", clean) == Guarded(verdict=clean, held_by=None)


def test_the_status_fails_while_an_important_or_security_finding_is_open() -> None:
    important: PostedFinding = PostedFinding(
        finding=_finding("Important", "src/a.py", "Error swallowed", False, "correctness"),
        head="a",
        anchor="line",
        comment_id=11,
        fixed=False,
    )
    secret: PostedFinding = PostedFinding(
        finding=_finding("Nit", "src/c.py", "Token in a log line", True, "security"),
        head="a",
        anchor="line",
        comment_id=12,
        fixed=False,
    )
    nit: PostedFinding = PostedFinding(
        finding=_finding("Nit", "src/d.py", "Word choice", False, "docs"),
        head="a",
        anchor="line",
        comment_id=13,
        fixed=False,
    )
    failed = verdict([important, secret, nit], frozenset(), frozenset())
    assert failed.state == "failure"
    assert failed.description.startswith("2 open Important findings, 1 security: src/a.py:3 Error swallowed")
    # Fixed by a later round, or its thread resolved with a reason: no longer open.
    fixed: tuple[PostedFinding, ...] = mark_fixed([important, secret, nit], open_blocking([important, secret]), [0])
    assert verdict(fixed, frozenset({12}), frozenset()).state == "success"
    assert verdict([nit], frozenset(), frozenset()).state == "success"
    assert len(verdict([important], frozenset(), frozenset()).description) <= 140


def test_the_answer_is_the_last_json_block_and_anything_else_fails_the_round() -> None:
    text: str = (
        'I read it.\n```json\n{"summary": "x", "findings": [], "fixed": []}\n```\nthen\n```json\n'
        '{"summary": "No issues found", "findings": [], "fixed": [0]}\n```'
    )
    assert answer_of(text) == SessionAnswer(summary="No issues found", findings=(), fixed=(0,))
    with pytest.raises(InvalidValueError, match="no ```json answer"):
        answer_of("No issues found.")
    with pytest.raises(InvalidValueError, match="not the shape"):
        answer_of('```json\n{"summary": "x", "findings": [{"tag": "Blocker"}], "fixed": []}\n```')


def test_an_inline_comment_may_stand_on_the_heads_lines_of_a_hunk_only() -> None:
    diff: str = (
        "diff --git a/src/a.py b/src/a.py\n--- a/src/a.py\n+++ b/src/a.py\n@@ -1,3 +1,4 @@\n line one\n-old two\n"
        "+new two\n+added three\n line four\ndiff --git a/gone.py b/gone.py\n--- a/gone.py\n+++ /dev/null\n"
        "@@ -1 +0,0 @@\n-gone\n"
    )
    assert commentable_lines(diff) == {"src/a.py": frozenset({1, 2, 3, 4})}


def test_the_session_may_only_read_the_worktree_and_the_brief_and_takes_none_of_the_worktrees_settings() -> None:
    tree: Path = Path("/private/var/folders/x/pr-7/tree")
    folder: Path = Path("/private/var/folders/x/pr-7/brief")
    argv: tuple[str, ...] = review_argv("claude", "Review it.", "opus", "high", tree, folder)
    assert "--restricted" in argv
    assert argv[argv.index("--add-dir") + 1] == str(folder)
    assert argv[argv.index("--tools") + 1] == "Read,Grep,Glob"
    allowed: list[str] = list(argv[argv.index("--allowedTools") + 1 : argv.index("--disallowedTools")])
    assert allowed == [f"{tool}(/{place}/**)" for place in (tree, folder) for tool in ("Read", "Grep", "Glob")]
    assert argv[argv.index("--disallowedTools") + 1 : argv.index("--disallowedTools") + 4] == (
        "Read(~/**)",
        "Grep(~/**)",
        "Glob(~/**)",
    )
    assert argv[argv.index("--setting-sources") + 1] == ""
    assert argv[argv.index("--mcp-config") + 1] == '{"mcpServers":{}}'
    assert {"--strict-mcp-config", "--disable-slash-commands", "--no-session-persistence"} <= set(argv)
    assert not any("Bash" in part or "Write" in part or "Edit" in part for part in argv)
    assert argv[3:5] == ("--model", "opus")
    assert "--model" not in review_argv("claude", "Review it.", "default", "default", tree, folder)
