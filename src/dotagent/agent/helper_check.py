"""The final check of a delegated result by a model of another family, before the result reaches its parent (items
1929 and 2114)."""

from dotagent.agent.goal_chain import other_family_checker, usable_check_chain
from dotagent.agent.goal_faults import goal_check_fault_note
from dotagent.agent.lessons import LessonCase
from dotagent.agent.loop import AgentRun, RunOutcome, current_plan, follow_ups_of, scheduled_goal_end
from dotagent.agent.plan import PlanPayload, render_plan
from dotagent.agent.reflection import stored_case
from dotagent.agent.review import GoalRequest, GoalVerdict, shorten_reason
from dotagent.core.errors import ConfigError, MissingSecretError, ProviderError
from dotagent.core.logs import get_logger
from dotagent.llm.roles import ModelRoles
from dotagent.store.endings import GOAL_CHECK_MARK, HANDED_BACK_NOTE, classify_ending
from dotagent.store.models import RunRecord

log = get_logger(__name__)

# The newest observations in the store, on any of the supported run harnesses.
_RESULTS_READ: int = 60


async def check_helper_result(agent: AgentRun, roles: ModelRoles, outcome: RunOutcome) -> RunOutcome:
    """Check a helper's successful result once, on the models :func:`usable_check_chain` names for its model; a
    helper with no model of another family to ask reports unchecked, as before."""
    parent_id: str | None = agent.run.parent_run_id
    if parent_id is None or outcome.status != "done":
        return outcome
    if classify_ending(outcome.status, outcome.result) == "handed_back":
        # A part handed back says itself that it was not reached (item 2243): a check would only cost a call, and its
        # "scheduled" verdict wrote a note over the hand-back, so the run that asked read it as done (item 2258).
        return outcome
    run: RunRecord = await agent.runtime.store.get_run(agent.run.id)
    chain: tuple[str, ...] = await usable_check_chain(
        agent.runtime.router, roles, agent.runtime.config.providers, run.model
    )
    if not chain:
        log.info("helper_check_no_other_family", run_id=run.id, worker=run.model, setting=roles.alternate_check())
        return outcome
    plan: PlanPayload = await current_plan(agent)
    case: LessonCase = stored_case(
        run.model_copy(update={"status": outcome.status, "result": outcome.result}),
        await agent.runtime.store.events_of_kind(run.id, "tool_result", _RESULTS_READ),
        agent.gate.ever_tainted,
    )
    # A schedule created by a helper belongs to the parent’s chat.
    parent: RunRecord = await agent.runtime.store.get_run(parent_id)
    follow_ups: str = await follow_ups_of(agent.runtime, parent)
    request: GoalRequest = GoalRequest(
        goal=run.goal,
        owner_words=agent.gate.instructions,
        plan=render_plan(plan.steps),
        targets=plan.targets,
        digest=case.digest,
        facts="",
        answer=outcome.result,
        claimed_success=True,
        keep_going=False,
        follow_ups=follow_ups,
        inspectable=False,
    )
    unproven: tuple[int, ...]
    try:
        verdict: GoalVerdict = await other_family_checker(
            agent.runtime.router,
            chain,
            agent.runtime.config.agent.model_call_timeout_s,
            f"{run.thread_id}:helper-goal",
            run.id,
        )(request)
    except (ConfigError, MissingSecretError, ProviderError) as error:
        log.error("helper_check_failed", run_id=run.id, models=list(chain), error=error.message, context=error.context)
        decision, reason, unproven = "error", goal_check_fault_note(error), ()
    else:
        decision, reason, unproven = verdict.decision, verdict.reason, verdict.unproven_steps
        if decision == "scheduled" and not follow_ups:
            decision = "continue"
            reason = f"{reason} No scheduled run in the parent’s chat can pick up what is left."
    await agent.runtime.bus.emit(
        run.id,
        "goal_check",
        {
            "decision": decision,
            "reason": shorten_reason(reason),
            "unproven_steps": list(unproven),
            "check": 1,
            "patience": 0,
            "final": True,
        },
        True,
    )
    return checked_end(decision, reason, outcome)


def checked_end(decision: str, reason: str, outcome: RunOutcome) -> RunOutcome:
    """What the check's ``decision`` makes of a helper's ``outcome``: a goal reached stands as done, ``improve`` too
    (item 1946: reached, with a better result in reach, which a final check cannot send it back for); one whose rest
    waits on a scheduled run is done with the check's words; a check no model could answer fails it, the answer
    kept, which the pages show as not verified (item 2249); a goal the check finds not reached hands the part back to
    the run that asked, done, with the check's words (item 2249, as item 2243 does for a helper's own finish): that run
    decides."""
    if decision in ("achieved", "improve"):
        return outcome
    if decision == "scheduled":
        return scheduled_goal_end(reason, outcome)
    if decision == "error":
        return outcome.model_copy(update={"status": "failed", "result": f"{outcome.result}{GOAL_CHECK_MARK}{reason}"})
    return outcome.model_copy(
        update={"status": "done", "result": f"{outcome.result}{GOAL_CHECK_MARK}{HANDED_BACK_NOTE} {reason}"}
    )
