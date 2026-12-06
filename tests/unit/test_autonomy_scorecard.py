"""Item 2425: the autonomy scorecard's numbers from a fixed set of tasks: the verified completion rate, the asks per
task, the revert rate and the median time from an ask's evidence to the owner's decision, per source too, and the
plain line that says when the revert rate rose week over week."""

from pydantic import JsonValue

from dotagent.autonomy.scorecard import (
    OwedPage,
    PageScore,
    RevertTrend,
    Scorecard,
    TaskOutcome,
    TaskSource,
    owed_page,
    page_line,
    render_report,
    revert_trend,
    score,
    verified_end,
)

_DAY_S: float = 86_400.0
NOW: float = 1_800_000_000.0


def _task(
    run_id: str,
    source: TaskSource,
    days_ago: float,
    verified: bool,
    waits: tuple[float, ...],
    asks: int,
    reverted: bool,
) -> TaskOutcome:
    return TaskOutcome(
        run_id=run_id,
        source=source,
        created_at=NOW - days_ago * _DAY_S,
        verified=verified,
        asks=asks,
        reverted=reverted,
        decision_waits=waits,
        page=None,
    )


TASKS: tuple[TaskOutcome, ...] = (
    _task("run_a", "chat", 1, True, (60.0, 300.0), 2, False),
    _task("run_b", "chat", 2, False, (), 0, True),
    _task("run_c", "routine", 3, True, (), 0, False),
    _task("run_d", "initiative", 4, False, (120.0,), 2, False),
    # The week before: three tasks, none taken back.
    _task("run_e", "initiative", 8, True, (), 0, False),
    _task("run_f", "routine", 9, True, (), 1, False),
    _task("run_g", "chat", 10, False, (), 0, False),
)


def test_the_scorecard_counts_verified_finishes_asks_reverts_and_the_median_wait() -> None:
    card: Scorecard = score(tuple(task for task in TASKS if task.created_at > NOW - 7 * _DAY_S))
    assert (card.tasks, card.verified, card.asks, card.reverted) == (4, 2, 4, 1)
    assert card.verified_rate == 0.5
    assert card.asks_per_task == 1.0
    assert card.revert_rate == 0.25
    # The waits of every answer, pooled: 60, 120 and 300 seconds.
    assert card.median_wait_s == 120.0
    by_source: dict[str, tuple[int, int, int, int]] = {
        row.source: (row.tasks, row.verified, row.asks, row.reverted) for row in card.by_source
    }
    assert by_source == {"chat": (2, 1, 2, 1), "routine": (1, 1, 0, 0), "initiative": (1, 0, 2, 0)}


def test_no_task_gives_no_rate_rather_than_zero() -> None:
    card: Scorecard = score(())
    assert (card.verified_rate, card.asks_per_task, card.revert_rate, card.median_wait_s) == (None, None, None, None)


def test_a_revert_rate_that_rose_week_over_week_is_said_plainly() -> None:
    trend: RevertTrend = revert_trend(TASKS, NOW)
    assert (trend.this_week.tasks, trend.this_week.reverted, trend.last_week.tasks, trend.last_week.reverted) == (
        4,
        1,
        3,
        0,
    )
    assert trend.rose
    card: Scorecard = score(tuple(task for task in TASKS if task.created_at > NOW - 7 * _DAY_S))
    lines: list[str] = render_report(card, trend, 7, NOW - 2 * _DAY_S)
    assert "WARNING: the revert rate rose week over week, from 0.0% (0 of 3 tasks) to 25.0% (1 of 4 tasks)." in lines


def test_a_revert_rate_that_did_not_rise_says_so_and_a_week_without_tasks_cannot_be_compared() -> None:
    steady: tuple[TaskOutcome, ...] = tuple(task.model_copy(update={"reverted": False}) for task in TASKS)
    trend: RevertTrend = revert_trend(steady, NOW)
    assert not trend.rose
    card: Scorecard = score(steady[:4])
    assert "The revert rate did not rise week over week: 0.0% (0 of 3 tasks), then 0.0% (0 of 4 tasks)." in (
        render_report(card, trend, 7, None)
    )
    alone: RevertTrend = revert_trend(steady[:4], NOW)
    assert not alone.rose
    assert "The revert rate cannot be compared week over week: the week before had no task." in (
        render_report(score(steady[:4]), alone, 7, None)
    )


def test_a_run_is_verified_by_its_last_proof_or_its_last_goal_check_and_only_when_done() -> None:
    passed: dict[str, JsonValue] = {"checks": [{"command": "make test", "by": "owner", "end": "passed"}]}
    failed: dict[str, JsonValue] = {
        "checks": [{"command": "make test", "by": "owner", "end": "passed"}, {"end": "failed"}]
    }
    assert verified_end("done", passed, None)
    assert not verified_end("done", failed, None)
    assert not verified_end("done", {"checks": []}, None)
    assert verified_end("done", None, "achieved")
    # An "achieved" a later goal check took back is not the run's last word.
    assert not verified_end("done", None, "improve")
    assert not verified_end("failed", passed, "achieved")


def test_the_plan_pages_owed_are_counted_verified_partly_done_and_after_a_reminder() -> None:
    """Item 2581: a page held by the end's assessment is verified, a run that ended partial is partly done, and a run
    sent back once that then showed the page counts as delivered after the reminder."""
    held: JsonValue = {"version": 1, "checks": [{"id": "o", "kind": "page", "state": "held", "evidence": [7]}]}
    lost: JsonValue = {"version": 1, "checks": [{"id": "o", "kind": "page", "state": "missing", "evidence": []}]}
    pages: tuple[OwedPage, ...] = (
        owed_page(None, held, False),
        owed_page(None, held, True),
        owed_page("partial", lost, True),
        owed_page("owner_wait", lost, False),
    )
    tasks: tuple[TaskOutcome, ...] = tuple(
        TASKS[0].model_copy(update={"run_id": f"run_p{index}", "page": page}) for index, page in enumerate(pages)
    )
    card: Scorecard = score((*tasks, TASKS[1]))
    assert card.pages == PageScore(owed=4, verified=2, partial=1, reminded=2, delivered_after_reminder=1)
    assert page_line(card.pages) == (
        "Plan pages: 4 tasks owed one; 2 verified (a page shown), 1 partly done, 1 ended otherwise (a wait, a stop, a"
        " failure); 2 sent back once for it, 1 of them then showed it."
    )
