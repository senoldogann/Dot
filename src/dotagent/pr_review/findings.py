"""What a review session's answer holds, what of it is posted, and the commit status it comes to (item 2428). Pure.

- The answer is one JSON object in the session's last message (:func:`answer_of`); anything else fails the round.
- A finding of the ``style`` category is never posted unless it blocks (the reviewer does not post style or clean-up
  findings), nor one still open from an earlier round, nor a ``Pre-existing`` one posted before (:func:`to_post`).
- The status is ``failure`` while a finding that is ``Important`` or a security finding stays open: not found fixed
  by a later round, and not answered (:func:`verdict`); ``success`` otherwise. Only someone with a say over the
  repository answers one (:data:`ANSWERING_ROLES`), never a pull request's author from outside it: a finding on a line
  or a file when its comment's thread is resolved and holds such a person's reply (:func:`thread_answered`); one in the
  review's text, which has no thread, when such a person's comment in the conversation names its key and says why
  (:func:`answered_keys`).
"""

import hashlib
import json
import re
from collections.abc import Collection, Sequence

from pydantic import JsonValue, ValidationError

from dotagent.core.errors import InvalidValueError
from dotagent.pr_review.model import AuthoredComment, Finding, PostedFinding, SessionAnswer, Verdict

STYLE_CATEGORY: str = "style"
_JSON_BLOCK: re.Pattern[str] = re.compile(r"```json\s*(\{.*?\})\s*```", re.DOTALL)
_DESCRIPTION_CHARS: int = 140
# The roles (GitHub's ``author_association``) whose comment answers a blocking finding: the owner and the repository's
# members and collaborators. A pull request's author from outside can resolve its threads too, and is not one of them.
ANSWERING_ROLES: frozenset[str] = frozenset({"OWNER", "MEMBER", "COLLABORATOR"})


def answer_of(text: str) -> SessionAnswer:
    """The session's answer: the last ```json block of ``text``, validated. Raises :class:`InvalidValueError` when
    there is none or it does not hold the answer's shape."""
    blocks: list[str] = _JSON_BLOCK.findall(text)
    if not blocks:
        raise InvalidValueError("the review session gave no ```json answer", {"tail": text[-500:]})
    try:
        raw: JsonValue = json.loads(blocks[-1])
        return SessionAnswer.model_validate(raw)
    except (json.JSONDecodeError, ValidationError) as error:
        raise InvalidValueError(
            "the review session's answer is not the shape asked for", {"error": str(error), "answer": blocks[-1][:500]}
        ) from error


def fingerprint(finding: Finding) -> str:
    """What makes two findings the same one across rounds: the file and the title, in lower case and single spaces."""
    return f"{finding.path}::{' '.join(finding.title.lower().split())}"


def to_post(findings: Sequence[Finding], posted: Sequence[PostedFinding]) -> tuple[Finding, ...]:
    """The findings of a round to post: no style finding that does not block (one that blocks is posted whatever its
    category says), none that is still open from an earlier round, and no Pre-existing one posted before."""
    open_before: set[str] = {fingerprint(item.finding) for item in posted if not item.fixed}
    reported: set[str] = {fingerprint(item.finding) for item in posted if item.finding.tag == "Pre-existing"}
    return tuple(
        finding
        for finding in findings
        if not (finding.category.lower() == STYLE_CATEGORY and not blocking(finding))
        and fingerprint(finding) not in open_before
        and not (finding.tag == "Pre-existing" and fingerprint(finding) in reported)
    )


def blocking(finding: Finding) -> bool:
    """Whether a finding holds the status at failure while it is open: an Important one, and a security one whatever
    its tag (a Pre-existing security hole blocks too)."""
    return finding.tag == "Important" or finding.security


def open_blocking(posted: Sequence[PostedFinding]) -> tuple[PostedFinding, ...]:
    """The posted findings that block and that no later round found fixed."""
    return tuple(item for item in posted if blocking(item.finding) and not item.fixed)


def mark_fixed(
    posted: Sequence[PostedFinding], earlier_open: Sequence[PostedFinding], fixed: Collection[int]
) -> tuple[PostedFinding, ...]:
    """``posted`` with the findings of ``earlier_open`` whose index the session named in ``fixed`` marked fixed."""
    done: set[str] = {
        f"{earlier_open[index].head}:{fingerprint(earlier_open[index].finding)}"
        for index in fixed
        if 0 <= index < len(earlier_open)
    }
    return tuple(
        item.model_copy(update={"fixed": True}) if f"{item.head}:{fingerprint(item.finding)}" in done else item
        for item in posted
    )


def answer_key(head: str, finding: Finding) -> str:
    """The key a comment of the conversation names to answer ``finding``, found on ``head``, in the review's text."""
    return "dot-" + hashlib.sha256(f"{head}:{fingerprint(finding)}".encode()).hexdigest()[:10]


def _gives_a_reason(body: str, key: str) -> bool:
    """Whether ``body`` says something besides ``key`` and the lines it quotes."""
    own: list[str] = [line for line in body.splitlines() if not line.lstrip().startswith(">")]
    return bool(" ".join(own).replace(key, "").replace("`", "").strip())


def thread_answered(replies: Sequence[AuthoredComment]) -> bool:
    """Whether the replies of a resolved thread (its comments after the finding's) hold an answer: one with words, by
    one of :data:`ANSWERING_ROLES`."""
    return any(reply.association in ANSWERING_ROLES and reply.body.strip() for reply in replies)


def answered_keys(keys: Collection[str], comments: Sequence[AuthoredComment]) -> frozenset[str]:
    """The ``keys`` a comment of :data:`ANSWERING_ROLES` names, quoted or written out, with a reason of its own."""
    return frozenset(
        key
        for key in keys
        for comment in comments
        if comment.association in ANSWERING_ROLES and key in comment.body and _gives_a_reason(comment.body, key)
    )


def _answered(item: PostedFinding, resolved: Collection[int], answered: Collection[str]) -> bool:
    if item.anchor == "review":
        return answer_key(item.head, item.finding) in answered
    return item.comment_id is not None and item.comment_id in resolved


def _short(text: str) -> str:
    return text if len(text) <= _DESCRIPTION_CHARS else text[: _DESCRIPTION_CHARS - 1] + "…"


def verdict(posted: Sequence[PostedFinding], resolved: Collection[int], answered: Collection[str]) -> Verdict:
    """The status of a pull request's head: failure while a blocking finding is open: not fixed, and not answered
    (its comment's id not among ``resolved``, the comments whose thread was resolved with a reply, or, for one in the
    review's text, its key not among ``answered``, :func:`answered_keys`)."""
    still: list[PostedFinding] = [item for item in open_blocking(posted) if not _answered(item, resolved, answered)]
    if not still:
        return Verdict(state="success", description="No open Important or security finding")
    security: int = sum(item.finding.security for item in still)
    first: Finding = still[0].finding
    noun: str = "finding" if len(still) == 1 else "findings"
    told: str = f", {security} security" if security else ""
    return Verdict(
        state="failure",
        description=_short(f"{len(still)} open Important {noun}{told}: {first.path}:{first.line} {first.title}"),
    )


def needs_human(reason: str) -> Verdict:
    """The status that stops the reviewer on a pull request for a human."""
    return Verdict(state="failure", description=_short(reason))
