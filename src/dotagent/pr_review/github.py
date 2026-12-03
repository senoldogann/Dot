"""The reviewer's ways to GitHub and git (item 2428): ``gh`` for the open pull requests, their words, the review with
its inline comments, the comments on a file as a whole, the threads resolved, the conversation's comments and the
commit status; ``git`` for the head's worktree and the diffs. Every
command goes through the ``run`` the caller gives (a test gives one that answers for ``gh``), and each raises when it
fails: nothing here passes a failure over."""

import asyncio
import json
import tempfile
from collections.abc import Awaitable, Callable, Sequence
from pathlib import Path

from pydantic import JsonValue

from dotagent.core.errors import DotError, InvalidValueError
from dotagent.core.logs import get_logger
from dotagent.core.types import FrozenModel
from dotagent.pr_review import STATUS_CONTEXT
from dotagent.pr_review.findings import thread_answered
from dotagent.pr_review.model import AuthoredComment, Finding, OpenPr, Verdict

type Runner = Callable[[Sequence[str], Path], Awaitable[str]]

log = get_logger(__name__)

# How many open pull requests a pass reads, and how many review threads of one: a full page is logged, as what lies
# past it is not read (a pull request past it is not reviewed; a thread past it does not count as answered).
PAGE: int = 100

# The review threads of a pull request, each with its comments (the finding's first, then the replies), their authors'
# roles and words, to tell which findings were answered.
_THREADS_QUERY: str = (
    """
query($owner: String!, $name: String!, $number: Int!) {
  repository(owner: $owner, name: $name) {
    pullRequest(number: $number) {
      reviewThreads(first: """
    + str(PAGE)
    + """) {
        nodes { isResolved comments(first: """
    + str(PAGE)
    + """) { nodes { databaseId authorAssociation body } } }
      }
    }
  }
}
"""
)


class PrWords(FrozenModel):
    """What a pull request says: its title and description, and the branch it goes into."""

    title: str
    body: str
    base: str


class InlineComment(FrozenModel):
    """An inline comment of a review: the finding, and the line of the head's file it stands on."""

    finding: Finding
    body: str


class PostedComment(FrozenModel):
    """A comment GitHub kept for a review: its id, file and line."""

    id: int
    path: str
    line: int | None


def _json(raw: str, what: str) -> JsonValue:
    try:
        loaded: JsonValue = json.loads(raw)
    except json.JSONDecodeError as error:
        raise InvalidValueError(f"{what} is not JSON", {"error": str(error), "output": raw[:500]}) from error
    return loaded


def _list(value: JsonValue, what: str) -> list[JsonValue]:
    if not isinstance(value, list):
        raise InvalidValueError(f"{what} is not a list", {"value": repr(value)[:300]})
    return value


def _object(value: JsonValue, what: str) -> dict[str, JsonValue]:
    if not isinstance(value, dict):
        raise InvalidValueError(f"{what} is not an object", {"value": repr(value)[:300]})
    return value


def comment_body(finding: Finding) -> str:
    """The text of a finding's comment: its tag (and security), title and explanation, signed by the reviewer."""
    security: str = " · security" if finding.security else ""
    return f"**{finding.tag}{security}**: {finding.title}\n\n{finding.body}\n\n<sub>{STATUS_CONTEXT}</sub>"


class GitHub:
    """``gh`` and ``git`` in the checkout ``repo``, through ``run``."""

    def __init__(self, repo: Path, run: Runner) -> None:
        self._repo: Path = repo
        self._run: Runner = run

    async def slug(self) -> str:
        """``owner/name`` of the repository."""
        raw: str = await self._run(("gh", "repo", "view", "--json", "nameWithOwner"), self._repo)
        name: JsonValue = _object(_json(raw, "gh repo view"), "gh repo view").get("nameWithOwner")
        if not isinstance(name, str) or "/" not in name:
            raise InvalidValueError("gh repo view gave no owner/name", {"output": raw[:300]})
        return name

    async def open_prs(self) -> tuple[OpenPr, ...]:
        """The open pull requests, with their head and whether each is a draft."""
        raw: str = await self._run(
            ("gh", "pr", "list", "--state", "open", "--limit", str(PAGE), "--json", "number,headRefOid,isDraft"),
            self._repo,
        )
        found: list[OpenPr] = []
        for item in _list(_json(raw, "gh pr list"), "gh pr list"):
            row: dict[str, JsonValue] = _object(item, "a pull request of gh pr list")
            found.append(
                OpenPr.model_validate(
                    {"number": row.get("number"), "head": row.get("headRefOid"), "draft": row.get("isDraft")}
                )
            )
        if len(found) >= PAGE:
            log.warning("pr_review_list_full", limit=PAGE)
        return tuple(found)

    async def words(self, number: int) -> PrWords:
        """The title, description and base branch of pull request ``number``."""
        raw: str = await self._run(("gh", "pr", "view", str(number), "--json", "title,body,baseRefName"), self._repo)
        row: dict[str, JsonValue] = _object(_json(raw, "gh pr view"), "gh pr view")
        return PrWords.model_validate(
            {"title": row.get("title"), "body": row.get("body"), "base": row.get("baseRefName")}
        )

    async def set_status(self, slug: str, head: str, verdict: Verdict) -> None:
        """Write the ``dot/review`` status of commit ``head``."""
        await self._run(
            (
                "gh", "api", "--method", "POST", f"repos/{slug}/statuses/{head}",
                "-f", f"state={verdict.state}", "-f", f"context={STATUS_CONTEXT}",
                "-f", f"description={verdict.description}",
            ),
            self._repo,
        )  # fmt: skip

    async def post_review(self, slug: str, number: int, head: str, text: str, comments: Sequence[InlineComment]) -> int:
        """Post a review of ``head`` (an ``event`` of COMMENT: it neither approves nor asks for changes, the status
        does) with ``text`` and ``comments`` on their lines. Returns the review's id."""
        payload: dict[str, JsonValue] = {
            "commit_id": head,
            "event": "COMMENT",
            "body": text,
            "comments": [
                {"path": item.finding.path, "line": item.finding.line, "side": "RIGHT", "body": item.body}
                for item in comments
            ],
        }
        with tempfile.TemporaryDirectory(prefix="dot-review-") as folder:
            request: Path = Path(folder) / "review.json"
            await asyncio.to_thread(request.write_text, json.dumps(payload), "utf-8")
            raw: str = await self._run(
                ("gh", "api", "--method", "POST", f"repos/{slug}/pulls/{number}/reviews", "--input", str(request)),
                self._repo,
            )
        review: JsonValue = _object(_json(raw, "the review posted"), "the review posted").get("id")
        if not isinstance(review, int):
            raise InvalidValueError("GitHub gave the review posted no id", {"output": raw[:300]})
        return review

    async def post_file_comment(self, slug: str, number: int, head: str, path: str, body: str) -> int:
        """Post ``body`` as a comment on file ``path`` of ``head`` as a whole (``subject_type`` ``file``: GitHub takes
        it on a file of the pull request's diff, and it opens a thread like an inline comment). A review takes no
        such comment, so it is a call of its own. Returns the comment's id."""
        raw: str = await self._run(
            (
                "gh", "api", "--method", "POST", f"repos/{slug}/pulls/{number}/comments", "-f", f"commit_id={head}",
                "-f", f"path={path}", "-f", "subject_type=file", "-f", f"body={body}",
            ),
            self._repo,
        )  # fmt: skip
        comment: JsonValue = _object(_json(raw, "the file comment posted"), "the file comment posted").get("id")
        if not isinstance(comment, int):
            raise InvalidValueError("GitHub gave the file comment posted no id", {"path": path, "output": raw[:300]})
        return comment

    async def conversation(self, slug: str, number: int) -> tuple[AuthoredComment, ...]:
        """Every comment of pull request ``number``'s conversation, each page of them, with its author's role."""
        raw: str = await self._run(
            ("gh", "api", "--paginate", "--slurp", f"repos/{slug}/issues/{number}/comments?per_page={PAGE}"),
            self._repo,
        )
        return tuple(
            AuthoredComment.model_validate({"body": row.get("body"), "association": row.get("author_association")})
            for page in _list(_json(raw, "the conversation"), "the conversation")
            for row in (_object(item, "a comment") for item in _list(page, "a page of the conversation"))
        )

    async def review_comments(self, slug: str, number: int, review: int) -> tuple[PostedComment, ...]:
        """The comments GitHub kept for review ``review`` of pull request ``number``."""
        raw: str = await self._run(("gh", "api", f"repos/{slug}/pulls/{number}/reviews/{review}/comments"), self._repo)
        return tuple(
            PostedComment.model_validate({"id": row.get("id"), "path": row.get("path"), "line": row.get("line")})
            for row in (_object(item, "a review comment") for item in _list(_json(raw, "the comments"), "the comments"))
        )

    async def resolved_comments(self, slug: str, number: int) -> frozenset[int]:
        """The ids of the first comments of the review threads of pull request ``number`` that were answered: resolved,
        with a reply under the finding that :func:`thread_answered` takes. A thread resolved with no such reply, the
        author's own from outside the repository included, is still open."""
        owner, name = slug.split("/", 1)
        raw: str = await self._run(
            (
                "gh", "api", "graphql", "-f", f"query={_THREADS_QUERY}", "-F", f"owner={owner}", "-F", f"name={name}",
                "-F", f"number={number}",
            ),
            self._repo,
        )  # fmt: skip
        data: dict[str, JsonValue] = _object(_object(_json(raw, "the threads"), "the threads").get("data"), "data")
        threads: JsonValue = _object(
            _object(_object(data.get("repository"), "repository").get("pullRequest"), "pullRequest").get(
                "reviewThreads"
            ),
            "reviewThreads",
        ).get("nodes")
        nodes: list[JsonValue] = _list(threads, "the review threads")
        if len(nodes) >= PAGE:
            log.warning("pr_review_threads_full", number=number, limit=PAGE)
        resolved: set[int] = set()
        for item in nodes:
            thread: dict[str, JsonValue] = _object(item, "a review thread")
            if thread.get("isResolved") is not True:
                continue
            rows: list[dict[str, JsonValue]] = [
                _object(row, "a comment")
                for row in _list(_object(thread.get("comments"), "comments").get("nodes"), "comments")
            ]
            replies: list[AuthoredComment] = [
                AuthoredComment.model_validate({"body": row.get("body"), "association": row.get("authorAssociation")})
                for row in rows[1:]
            ]
            if rows and isinstance(found := rows[0].get("databaseId"), int) and thread_answered(replies):
                resolved.add(found)
        return frozenset(resolved)

    async def fetch_head(self, number: int) -> None:
        """Fetch pull request ``number``'s head from ``origin``; :meth:`fetch_base` fetches its base."""
        await self._run(("git", "fetch", "--quiet", "origin", f"pull/{number}/head"), self._repo)

    async def fetch_base(self, base: str) -> None:
        """Fetch branch ``base`` from ``origin``, as ``origin/<base>``."""
        await self._run(("git", "fetch", "--quiet", "origin", base), self._repo)

    async def base_file(self, base: str, path: str) -> str:
        """``path`` as the tip of ``origin/<base>`` holds it."""
        return await self._run(("git", "show", f"origin/{base}:{path}"), self._repo)

    async def base_holds(self, base: str, path: str) -> bool:
        """Whether the tip of ``origin/<base>`` holds ``path``: a tree lookup that succeeds and names it, or names
        nothing. A lookup that fails (no such ref, a broken repository, git that could not start or timed out) raises,
        so the round fails rather than read the failure as a tree without the file."""
        listed: str = await self._run(("git", "ls-tree", "--name-only", f"origin/{base}", "--", path), self._repo)
        return listed.strip() == path

    async def add_worktree(self, folder: Path, head: str) -> None:
        """A clean worktree of commit ``head`` at ``folder``, detached, its symbolic links checked out as plain files
        holding their target: a link the pull request adds can point the session nowhere outside the worktree."""
        await self._run(
            ("git", "-c", "core.symlinks=false", "worktree", "add", "--quiet", "--detach", str(folder), head),
            self._repo,
        )

    async def remove_worktree(self, folder: Path) -> None:
        await self._run(("git", "worktree", "remove", "--force", str(folder)), self._repo)

    async def diff(self, start: str, head: str) -> str:
        """``git diff`` of ``start`` to ``head``."""
        return await self._run(("git", "diff", "--no-color", "--no-ext-diff", start, head), self._repo)

    async def changed_files(self, start: str, head: str) -> frozenset[str]:
        """The files that differ between ``start`` and ``head``."""
        raw: str = await self._run(("git", "diff", "--name-only", "--no-ext-diff", start, head), self._repo)
        return frozenset(line for line in raw.splitlines() if line)

    async def merge_base(self, base: str, head: str) -> str:
        """Where ``head`` left ``origin/<base>``."""
        return (await self._run(("git", "merge-base", f"origin/{base}", head), self._repo)).strip()

    async def is_commit(self, sha: str) -> bool:
        """Whether ``sha`` is a commit of the checkout (a head force-pushed away may be gone)."""
        try:
            await self._run(("git", "cat-file", "-e", f"{sha}^{{commit}}"), self._repo)
        except DotError:
            # A failed cat-file has one answer: there is no such commit here.
            return False
        return True
