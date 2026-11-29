"""What each schedule's runs came to beside what they spent, and the period's whole (item 2139): the counts the store
reads, the quiet firings each schedule's watched sources kept from starting a run (item 2138), and the dollars of the
price list (item 1856)."""

from collections.abc import Sequence

from dotagent.llm.pricing import CostEstimate, PriceBook, TokenUse, estimate
from dotagent.scheduler.watch import quiet_since, read_state
from dotagent.store.db import Store
from dotagent.store.models import ScheduleRecord
from dotagent.store.results import ResultCount, RoutineResults, UsageResults, saved_tokens

_NONE: ResultCount = ResultCount(runs=0, verified=0, tokens=0)


async def routine_results(
    store: Store, book: PriceBook | None, sizes: Sequence[int], since: float
) -> tuple[RoutineResults, ...]:
    """The results since ``since`` of each schedule there is, in the order the store lists them."""
    counts: dict[str, ResultCount] = await store.routines_since(since)
    uses: dict[str, list[TokenUse]] = await store.token_uses_of_schedules(since, sizes)
    schedules: list[ScheduleRecord] = await store.list_schedules()
    found: list[RoutineResults] = []
    for record in schedules:
        count: ResultCount = counts.get(record.id, _NONE)
        quiet: int = quiet_since(await read_state(store, record.id), since) if record.options.watch else 0
        found.append(
            RoutineResults(
                schedule_id=record.id,
                runs=count.runs,
                verified=count.verified,
                tokens=count.tokens,
                quiet=quiet,
                saved_tokens=saved_tokens(count, quiet),
                cost=estimate(book, uses.get(record.id, []), sizes),
            )
        )
    return tuple(found)


async def usage_results(
    store: Store, routines: Sequence[RoutineResults], cost: CostEstimate, since: float
) -> UsageResults:
    """The period's results: every run begun since ``since`` that has ended, the quiet firings and the tokens they
    saved of ``routines``, and ``cost``, what all of the period's runs cost."""
    count: ResultCount = await store.ended_since(since)
    return UsageResults(
        runs=count.runs,
        verified=count.verified,
        tokens=count.tokens,
        quiet=sum(routine.quiet for routine in routines),
        saved_tokens=sum(routine.saved_tokens for routine in routines),
        cost=cost,
    )
