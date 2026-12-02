"""Which round a pull request's new head is, and what it reviews (item 2430, REVIEW.md "Re-reviews"): the first
``full_rounds`` rounds read the whole diff; after them a round reads only what changed since the last round's head;
round ``max_rounds`` reviews nothing and stops for a human, and the reviewer then leaves that pull request alone. A
round is one new head reviewed: a pass that finds the head already reviewed is none. Pure."""

from dotagent.pr_review.model import OpenPr, PrRecord, RoundPlan

NEEDS_HUMAN: str = "needs human"


def plan_round(pr: OpenPr, record: PrRecord | None, full_rounds: int, max_rounds: int) -> RoundPlan:
    """What to do with ``pr``, whose earlier rounds ``record`` keeps (``None``: never reviewed)."""
    if pr.draft:
        return RoundPlan(action="skip", round=0, scope="full", since=None, reason="a draft")
    if record is not None and record.reviewed_head == pr.head:
        return RoundPlan(action="skip", round=record.rounds, scope="full", since=None, reason="no new commit")
    if record is not None and record.needs_human:
        return RoundPlan(
            action="needs_human",
            round=record.rounds,
            scope="full",
            since=None,
            reason=f"{NEEDS_HUMAN}: the review round cap was reached before this commit",
        )
    done: int = 0 if record is None else record.rounds
    upcoming: int = done + 1
    if upcoming >= max_rounds:
        return RoundPlan(
            action="needs_human",
            round=upcoming,
            scope="full",
            since=None,
            reason=f"{NEEDS_HUMAN}: the cap of {max_rounds} review rounds was reached after {done}",
        )
    if upcoming <= full_rounds or record is None or record.reviewed_head is None:
        return RoundPlan(action="review", round=upcoming, scope="full", since=None, reason="a full round")
    return RoundPlan(
        action="review",
        round=upcoming,
        scope="since_last",
        since=record.reviewed_head,
        reason="the diff since the last round",
    )
