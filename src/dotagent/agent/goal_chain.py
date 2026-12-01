"""The goal check that goes on to the next model when its own cannot answer (item 1354).

A goal-mode run that ends is checked once by the review model. When that model's quota, rate, credits or key are spent
the check cannot run, and the run ended ``failed`` although its work was done: on 2026-11-23 five of the nine failed
goal-mode runs of the owner's Dot failed for that alone (HTTP 429, "resets in 116 h"). This module asks the review model
first and, when it cannot answer for a while (:func:`dotagent.llm.router.unavailable_reason`), each model of
``[models] standby`` after it, as the run itself moves to a standby model when its own is spent (item 1225). Any other
error is raised as it comes, and when no model can answer the first one's error is raised, naming every model asked, so
the run says why it was not checked. A model the router holds paused is left out while another can be asked, as the
learning's questions do (a call to it spends the connector's retries on an answer its provider has refused already);
the first standby model is often the run's own, so the check may then be the run's own model's: the log line
``goal_check_passed_on`` says so.

A check model whose server is down goes on to the next one too (item 2273): an HTTP 5xx its connector retried first, a
connection that failed, an answer that did not come in time. On 2026-11-30 three finished runs of the owner's Dot ended
failed, one of them a schedule that had posted and read back its posts, because the first model of the automatic
other-family chain answered HTTP 503 ("high demand") after 49 to 164 s, which was raised as it came though the review
model and the standby one stood next in the chain (:func:`dotagent.llm.roles.other_family_chain`). An answer that is no
verdict is still raised as it comes: that is the model's doing, which the question's own attempts ask again.

Only the goal check goes on this way. The review of a run's actions (``dotagent.agent.review``) is not touched: it asks
its one model and never another.
"""

import time
from collections.abc import Callable, Collection, Sequence

from dotagent.agent.helpers import keyed_providers
from dotagent.agent.review import GoalChecker, GoalRequest, GoalVerdict, goal_checker_for
from dotagent.config import ProvidersConfig
from dotagent.core.errors import (
    ConfigError,
    DotError,
    ProviderHttpError,
    ProviderProtocolError,
    ProviderTransportError,
)
from dotagent.core.logs import get_logger
from dotagent.llm.claude_code import CLAUDE_CODE_PROVIDER
from dotagent.llm.roles import OTHER_FAMILY_AUTO, ModelRoles
from dotagent.llm.router import ModelRouter, parse_model_ref, unavailable_reason

log = get_logger(__name__)


def _label(model: str) -> str:
    """``model``'s label as the router pauses it, or the reference itself when it cannot be read."""
    try:
        return parse_model_ref(model).label
    except ConfigError:
        return model


_SERVER_ERRORS: int = 500
# How the review model's answer that called no tool is said (`agent/review.py`, the typed answer's reader).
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


def goal_checker_with_standby(
    router: ModelRouter,
    review_model: str,
    standby: Sequence[str],
    timeout_s: float,
    session_key: str,
    run_id: str | None,
) -> GoalChecker:
    """The goal checker of run ``run_id`` asking ``review_model`` and then, when it cannot answer, each of ``standby``
    in turn (a model named twice is asked once)."""
    models: list[str] = list(dict.fromkeys((review_model, *standby)))
    return check_with_standby(
        [(model, goal_checker_for(router, model, timeout_s, session_key, run_id)) for model in models],
        run_id,
        lambda: set(router.paused(time.time())),
    )


def usable_candidates(candidates: Sequence[str], keyed: Collection[str]) -> tuple[str, ...]:
    """The ``candidates`` whose provider is one of ``keyed`` (it has the key it needs) or the owner's Claude plan, in
    their order (item 2114: a model the owner has keys or a plan for)."""
    return tuple(
        model
        for model in candidates
        if parse_model_ref(model).provider in keyed or parse_model_ref(model).provider == CLAUDE_CODE_PROVIDER
    )


async def usable_check_chain(
    router: ModelRouter, roles: ModelRoles, providers: ProvidersConfig, worker: str
) -> tuple[str, ...]:
    """:meth:`ModelRoles.check_chain` for ``worker``, the automatic check's candidates limited to
    :func:`usable_candidates`. The keys are read (the Keychain may be) only for the automatic check: "off" and a named
    model use no candidate."""
    if roles.alternate_check() != OTHER_FAMILY_AUTO:
        return roles.check_chain(worker, ())
    candidates: tuple[str, ...] = roles.check_candidates()
    keyed: frozenset[str] = await keyed_providers(providers, router.custom, candidates)
    return roles.check_chain(worker, usable_candidates(candidates, keyed))


def goal_checker_for_run(
    router: ModelRouter,
    roles: ModelRoles,
    providers: ProvidersConfig,
    worker: Callable[[], str],
    timeout_s: float,
    session_key: str,
    run_id: str,
) -> GoalChecker:
    """The goal checker of run ``run_id``: a model of another family than the worker's when one can be asked
    (:func:`usable_check_chain`, items 1929 and 2114), else the usual check. The worker and the setting are read at
    each check, as the run may have moved to a standby model and the owner may have chosen another check model."""
    usual: GoalChecker = goal_checker_with_standby(
        router, roles.review(), roles.standby(), timeout_s, session_key, run_id
    )

    async def check(request: GoalRequest) -> GoalVerdict:
        chain: tuple[str, ...] = await usable_check_chain(router, roles, providers, worker())
        if not chain:
            return await usual(request)
        return await other_family_checker(router, chain, timeout_s, session_key, run_id)(request)

    return check


def other_family_checker(
    router: ModelRouter, chain: Sequence[str], timeout_s: float, session_key: str, run_id: str
) -> GoalChecker:
    """A goal checker asking each model of ``chain`` (not empty) in turn, the next when one cannot answer for now."""
    return check_with_standby(
        [(model, goal_checker_for(router, model, timeout_s, session_key, run_id)) for model in chain],
        run_id,
        lambda: set(router.paused(time.time())),
    )
