"""``dotx impossible check``: run the checks of IMPOSSIBLE.md's entries again (item 2484,
:mod:`dotagent.impossible.probe`). Each request goes out at most three times when the network fails it, with a warning
per failed try; a check that still cannot reach its server is reported as failed, and the command then exits with 1."""

import asyncio
import sys
import time

import httpx2

from dotagent.cli_commands import Command, ImpossibleCheckCommand
from dotagent.core.retry import RetryPolicy, retry_async
from dotagent.impossible.entries import ImpossibleEntry, ImpossibleError, entries_path, parse_entries
from dotagent.impossible.probe import CheckResult, check_entry, render_results, select_entries

_RETRY: RetryPolicy = RetryPolicy(attempts=3, base_delay_s=1.0, max_delay_s=4.0)
_TIMEOUT_S: float = 20.0


async def cmd_impossible_check(command: ImpossibleCheckCommand) -> int:
    path = entries_path()
    entries: tuple[ImpossibleEntry, ...] = select_entries(
        parse_entries(await asyncio.to_thread(path.read_text, encoding="utf-8")), command.id
    )
    async with httpx2.AsyncClient(timeout=_TIMEOUT_S, follow_redirects=False) as client:

        async def send(request: httpx2.Request) -> httpx2.Response:
            return await retry_async(
                lambda: client.send(request),
                lambda exc: isinstance(exc, httpx2.TransportError),
                lambda _exc: None,
                _RETRY,
                "impossible_check",
            )

        results: tuple[CheckResult, ...] = tuple(await asyncio.gather(*(check_entry(one, send) for one in entries)))
    checked_at: str = time.strftime("%Y-%m-%d %H:%M %Z")
    sys.stdout.write("\n".join([f"{path}, checked {checked_at}:", "", *render_results(results)]) + "\n")
    return 1 if any(result.verdict == "failed" for result in results) else 0


async def dispatch(command: Command) -> int:
    """Carry out one of this module's commands."""
    match command:
        case ImpossibleCheckCommand():
            return await cmd_impossible_check(command)
        case _:
            raise ImpossibleError("not a command of this module", {"name": command.name})
