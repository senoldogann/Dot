"""The records of the pull request reviewer (item 2428)."""

from typing import Literal

from dotagent.core.types import FrozenModel

type FindingTag = Literal["Important", "Nit", "Pre-existing"]
type StatusState = Literal["pending", "success", "failure", "error"]
type RoundScope = Literal["full", "since_last"]
# Where a posted finding stands on GitHub: an inline comment on its ``line`` of the diff; a comment on its ``file`` as a
# whole (a file of the diff, its line outside the diff's hunks); or the ``review``'s own text (a file outside the diff,
# where GitHub takes no comment).
type Anchor = Literal["line", "file", "review"]


class OpenPr(FrozenModel):
    """An open pull request as ``gh pr list`` gives it."""

    number: int
    head: str
    draft: bool


class Finding(FrozenModel):
    """One finding of a review: its tag, whether it is a security finding, the file and line it is on (``line`` 0: the
    file as a whole), a short title and the explanation. ``category`` names its kind; a ``style`` finding is never
    posted."""

    tag: FindingTag
    security: bool
    category: str
    path: str
    line: int
    title: str
    body: str


class PostedFinding(FrozenModel):
    """A finding posted on a pull request: the head it was found on, where it stands (:data:`Anchor`), the comment
    whose thread answers it (``None`` for one in the review's text, and for a comment whose id is not read or that is
    not posted yet), and whether a later round found it fixed."""

    finding: Finding
    head: str
    anchor: Anchor
    comment_id: int | None
    fixed: bool


class PrRecord(FrozenModel):
    """What the reviewer keeps of one pull request: the last head it reviewed (``None`` before the first), how many
    rounds it took, the head each round reviewed, the findings it posted, how many tries at the current head failed,
    and whether it stopped for a human (``[pr_review] max_rounds`` reached)."""

    number: int
    reviewed_head: str | None
    rounds: int
    heads: tuple[str, ...]
    posted: tuple[PostedFinding, ...]
    failed_tries: int
    # The head the failed tries were at: a new head starts the count again.
    failed_head: str | None
    needs_human: bool
    # The state of the last status written on ``reviewed_head`` (``None``: not written yet, a pass writes it), so that a
    # pass writes one only when it changes.
    status: StatusState | None
    # The SHA-256 of the pull request's whole diff at ``reviewed_head``: a new head with the same diff (a push that only
    # brings the base in) is no round.
    diff_digest: str | None
    # The open pull request whose failure on the same commit kept this one's success off it (``None``: none did); such a
    # failure is no finding of this pull request's, and each pass weighs it again.
    held_by: int | None
    # The review posted whose comments' ids were not read yet (a pass cut after the post); the next pass reads them.
    unread_review: int | None


class ReviewState(FrozenModel):
    """Everything the reviewer keeps, by pull request number."""

    records: dict[int, PrRecord]


class SessionAnswer(FrozenModel):
    """What a review session answered: its summary, its findings, and the ``fixed`` indexes, into the list of earlier
    open findings it was given, of those it found fixed by this head."""

    summary: str
    findings: tuple[Finding, ...]
    fixed: tuple[int, ...]


class RoundPlan(FrozenModel):
    """What to do with one pull request at this pass: ``skip`` it (a draft, or its head already reviewed), ``review``
    it (round ``round`` over ``scope``: the whole diff, or what changed since ``since``), or stop for a human."""

    action: Literal["skip", "review", "needs_human"]
    round: int
    scope: RoundScope
    since: str | None
    reason: str


class AuthoredComment(FrozenModel):
    """A comment of a pull request, in its conversation or in a review thread: its words, and its author's role in the
    repository as GitHub gives it (``author_association``: ``OWNER``, ``MEMBER``, ``COLLABORATOR``, ``CONTRIBUTOR``,
    ``NONE``...)."""

    body: str
    association: str


class Verdict(FrozenModel):
    """The commit status to write: its state and its description (at most 140 characters, as GitHub takes)."""

    state: StatusState
    description: str
