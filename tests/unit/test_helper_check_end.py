"""A helper's final check ends a reached goal as done, ``improve`` too (item 1946, the pre-push review of its merge with
main): the check cannot send the helper back, and a better result in reach is no failure."""

import asyncio
from types import SimpleNamespace
from typing import cast

from dotagent.agent.helper_check import check_helper_result, checked_end
from dotagent.agent.loop import AgentRun, RunOutcome
from dotagent.llm.roles import ModelRoles
from dotagent.store.endings import GOAL_CHECK_MARK, GOAL_CHECK_UNAVAILABLE, HANDED_BACK_NOTE, classify_ending

_DONE: RunOutcome = RunOutcome(status="done", result="The cheapest flight is 120 EUR.", needs="")


def test_a_reached_goal_stands_and_one_not_reached_is_handed_back_with_the_answer_kept() -> None:
    """Item 2249: a goal the check finds not reached hands the part back to the run that asked, done, with the check's
    words (as item 2243 does for a helper's own finish); a check no model could answer fails it, the answer kept."""
    assert checked_end("achieved", "It is there.", _DONE) == _DONE
    assert checked_end("improve", "A later flight is 10 EUR cheaper.", _DONE) == _DONE
    back: RunOutcome = checked_end("continue", "No price was read.", _DONE)
    assert (back.status, back.result) == (
        "done",
        f"{_DONE.result}{GOAL_CHECK_MARK}{HANDED_BACK_NOTE} No price was read.",
    )
    assert classify_ending(back.status, back.result) == "handed_back"
    unchecked: RunOutcome = checked_end("error", f"{GOAL_CHECK_UNAVAILABLE} (no key)", _DONE)
    assert (
        unchecked.status == "failed" and classify_ending(unchecked.status, unchecked.result) == "goal_check_unavailable"
    )


def test_a_part_handed_back_is_not_checked_again() -> None:
    """Item 2258: a helper's part already handed back is not given to the check of another family, whose "scheduled"
    verdict wrote a note over the hand-back and the run that asked read it as done; nothing of the runtime is asked."""
    back: RunOutcome = RunOutcome(status="done", result=f"Not all of it.{GOAL_CHECK_MARK}{HANDED_BACK_NOTE}", needs="")
    agent: AgentRun = cast(AgentRun, SimpleNamespace(run=SimpleNamespace(parent_run_id="run_lead", id="run_helper")))
    assert asyncio.run(check_helper_result(agent, cast(ModelRoles, None), back)) == back
