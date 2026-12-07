"""The goal check that goes on to the next model when its own cannot answer (item 1354).

A goal-mode run that ends is checked once by the main model. When that model's quota, rate, credits or key are spent
the check cannot run, and the run ended ``failed`` although its work was done: on 2026-11-23 five of the nine failed
goal-mode runs of the owner's Dot failed for that alone (HTTP 429, "resets in 116 h"). This module asks the main model
first and, when it cannot answer for a while (:func:`dotagent.llm.router.unavailable_reason`), each model of
``[models] standby`` after it, as the run itself moves to a standby model when its own is spent (item 1225). Any other
error is raised as it comes, and when no model can answer the first one's error is raised, naming every model asked, so
the run says why it was not checked. A model the router holds paused is left out while another can be asked, as the
learning's questions do (a call to it spends the connector's retries on an answer its provider has refused already);
the first standby model is often the run's own, so the check may then be the run's own model's: the log line
``goal_check_passed_on`` says so.

A check model whose server is down goes on to the next one too (item 2273): an HTTP 5xx its connector retried first, a
connection that failed, an answer that did not come in time. An answer that is no verdict is still raised as it comes:
that is the model's doing, which the question's own attempts ask again.

Only the goal check goes on this way. The review of a run's actions (``dotagent.agent.review``) is not touched: it asks
its one model and never another.
"""

import time
from collections.abc import Callable, Collection, Sequence

from dotagent.agent.review import GoalChecker, GoalRequest, GoalVerdict, goal_checker_for
from dotagent.core.errors import (
    ConfigError,
    DotError,
    ProviderHttpError,
    ProviderProtocolError,
    ProviderTransportError,
)
from dotagent.core.logs import get_logger
from dotagent.llm.router import ModelRouter, parse_model_ref, unavailable_reason

log = get_logger(__name__)


def _label(model: str) -> str:
    """``model``'s label as the router pauses it, or the reference itself when it cannot be read."""
    try:
        return parse_model_ref(model).label
    except ConfigError:
        return model


_SERVER_ERRORS: int = 500
# How the main model's answer that called no tool is said (`agent/review.py`, the typed answer's reader).
_NO_TOOL_CALL: str = "the review model did not call "


def cannot_answer_reason(error: Exception) -> str | None:
    """Why the model whose check raised ``error`` cannot give it for now, which says nothing of the run it was asked
    about: what :func:`dotagent.llm.router.unavailable_reason` names (a quota, a rate, credits, a key), a server that
    answered an HTTP 5xx, or one that could not be reached or did not answer in time (item 2273), or a model that
    answered without calling the verdict's tool at all, after its own retry (item 2311: Gemma wrote the verdict as JSON
    text, and four runs ended "not verified" with Claude next in line). ``None`` for any other error: a verdict that was
    called but holds no decision, or one the run's record does not back, is that model's answer and is not shopped
    around."""
    spent: str | None = unavailable_reason(error)
    if spent is not None:
        return spent
    if isinstance(error, ProviderProtocolError) and error.message.startswith(_NO_TOOL_CALL):
        return "answered without the verdict's tool"
    if isinstance(error, ProviderHttpError) and error.status >= _SERVER_ERRORS:
        return f"server error {error.status}"
    if isinstance(error, ProviderTransportError):
        # One class holds a connection that failed and an answer that did not come in time; the wait that ran out
        # says how long it was (``timeout_s``, :func:`dotagent.agent.review._attempt`).
        return "no answer in time" if "timeout_s" in error.context else "not reached"
    return None


def check_with_standby(
    checkers: Sequence[tuple[str, GoalChecker]],
    run_id: str | None,
    paused: Callable[[], Collection[str]] = lambda: (),
) -> GoalChecker:
    """A goal checker that asks the first of ``checkers`` (a model's reference and its checker) and, for an answer it
    cannot give for a while, the next one, until one answers. A model whose label ``paused`` names when the check comes
    is left out while another can be asked. ``checkers`` is not empty."""
    if not checkers:
        raise ValueError("a goal check needs at least one model to ask")

    async def check(request: GoalRequest) -> GoalVerdict:
        held: Collection[str] = paused()
        ready: list[tuple[str, GoalChecker]] = [pair for pair in checkers if _label(pair[0]) not in held]
        asked: list[tuple[str, GoalChecker]] = ready or list(checkers[:1])
        first: DotError | None = None
        passed: list[str] = [f"{model} (paused)" for model, _ in checkers if all(model != name for name, _ in asked)]
        for model, checker in asked:
            if first is not None:
                log.warning("goal_check_passed_on", run_id=run_id, passed=passed[-1], to=model)
            try:
                return await checker(request)
            except DotError as error:
                reason: str | None = cannot_answer_reason(error)
                if reason is None:
                    raise
                first = first or error
                passed.append(f"{model} ({reason})")
        assert first is not None
        if len(passed) > 1:
            first.message = f"{first.message}; no model could take it: {', '.join(passed)}"
            first.context["asked"] = list(passed)
        raise first

    return check


def goal_checker_for_run(
    router: ModelRouter,
    main_model: str,
    standby: Sequence[str],
    timeout_s: float,
    session_key: str,
    run_id: str | None,
) -> GoalChecker:
    """The goal checker of run ``run_id`` asking ``main_model`` and then, when it cannot answer, each of ``standby`` in
    turn (a model named twice is asked once)."""
    models: list[str] = list(dict.fromkeys((main_model, *standby)))
    return check_with_standby(
        [(model, goal_checker_for(router, model, timeout_s, session_key, run_id)) for model in models],
        run_id,
        lambda: set(router.paused(time.time())),
    )
