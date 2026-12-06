"""The look at Dot's own record (items 919-921, 2727): once a night, and when the owner asks, Dot reads what its record
shows since the last look into the book of problems (:mod:`dotagent.repair.problems`) and tells the owner of each
problem that has now been seen often enough (``[repair] least_seen``) to be worth their reading. Nothing is fixed: the
book says what broke, and the owner decides what to do with it."""

import asyncio
import time
from pathlib import Path

from dotagent.core.logs import get_logger
from dotagent.core.paths import log_dir
from dotagent.core.text import redact_known
from dotagent.notify.owner import tell_owner
from dotagent.repair.problems import (
    BOOK_KEY,
    UNSETTLED,
    Book,
    Problem,
    Sighting,
    read_book,
    sightings_since,
    with_sightings,
)
from dotagent.runtime import Runtime
from dotagent.secrets import known_secrets

log = get_logger(__name__)

# When this process began, as near as it is known: the daemon imports this module as it starts its scheduler. A fixed
# problem is open again only when it is seen by code that began after it was fixed (:func:`fixed_again`).
PROCESS_STARTED_AT: float = time.time()
# The daemon's log, where the errors a look reads are.
LOG_NAME: str = "dotx.log"
# How far back the first look reads: the week before it.
FIRST_LOOK_S: float = 7 * 24 * 3600.0
TITLE: str = "Dot noticed a problem of its own"
_PAGE: str = "#/settings/repair"
# The problems a tell names; the rest are counted.
_NAMED: int = 3


def newly_reported(before: Book, after: Book, least_seen: int) -> tuple[Problem, ...]:
    """The problems of ``after`` that are unsettled and have been seen ``least_seen`` times or more, but were not so in
    ``before``: seen often enough by this look, or open again after it was fixed. The most seen first."""
    earlier: dict[str, Problem] = {problem.id: problem for problem in before.problems}
    fresh: list[Problem] = []
    for problem in after.problems:
        if problem.status not in UNSETTLED or problem.count < least_seen:
            continue
        seen: Problem | None = earlier.get(problem.id)
        if seen is None or seen.status not in UNSETTLED or seen.count < least_seen:
            fresh.append(problem)
    return tuple(sorted(fresh, key=lambda problem: (-problem.count, -problem.last_at)))


def words_of(problems: tuple[Problem, ...]) -> str:
    """What a tell says of ``problems``: the first few by their words, and how many more."""
    named: str = "; ".join(problem.title for problem in problems[:_NAMED])
    more: int = len(problems) - _NAMED
    return named if more <= 0 else f"{named}; and {more} more"


async def look(runtime: Runtime, now: float, running_since: float) -> Book:
    """Read Dot's record since the last look into the book, keep it and tell the owner what is new in it; the book as
    kept. The first look reads the week before ``now``."""
    store = runtime.store
    before: Book = read_book(await store.kv_get(BOOK_KEY))
    since: float = before.looked_at if before.looked_at is not None else now - FIRST_LOOK_S
    # Masked before a title is made of them (item 943): a title's numbers are written <n>, after which a secret with
    # digits is no longer known by its words, and a title reaches the page and the push.
    known: tuple[str, ...] = await asyncio.to_thread(known_secrets, filled=True)
    log_file: Path = log_dir() / LOG_NAME
    sightings: list[Sighting] = [
        sighting.model_copy(
            update={"words": redact_known(sighting.words, known), "evidence": redact_known(sighting.evidence, known)}
        )
        for sighting in await sightings_since(store, since, log_file)
    ]
    after: Book = with_sightings(before, sightings, now, running_since)
    await store.kv_set(BOOK_KEY, after.model_dump_json())
    fresh: tuple[Problem, ...] = newly_reported(before, after, runtime.config.repair.least_seen)
    log.info("repair_look_done", sightings=len(sightings), reported=len(fresh))
    if fresh:
        await tell_owner(runtime.bus, TITLE, words_of(fresh), _PAGE, "system", "")
    return after
