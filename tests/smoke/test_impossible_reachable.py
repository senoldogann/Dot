"""Item 2484: every MCP server IMPOSSIBLE.md names is checked again as ``dotx impossible check`` checks it, against the
real service: Dot's sign-in client opens it with an initialize and no token and reads its sign-in metadata by GET, up
to the registration, which it does not send. Each check ends with a verdict, never on a server it could not reach."""

from collections.abc import AsyncIterator

import httpx2
import pytest

from dotagent.impossible.entries import ImpossibleEntry, McpSignInCheck, entries_path, parse_entries
from dotagent.impossible.probe import CheckResult, check_entry

pytestmark = pytest.mark.internet

_SIGN_INS: tuple[ImpossibleEntry, ...] = tuple(
    entry
    for entry in parse_entries(entries_path().read_text(encoding="utf-8"))
    if isinstance(entry.check, McpSignInCheck)
)


@pytest.fixture
async def client() -> AsyncIterator[httpx2.AsyncClient]:
    async with httpx2.AsyncClient(timeout=30, follow_redirects=False) as opened:
        yield opened


@pytest.mark.parametrize("entry", _SIGN_INS, ids=lambda entry: entry.id)
async def test_each_server_of_impossible_md_is_checked_to_a_verdict(
    client: httpx2.AsyncClient, entry: ImpossibleEntry
) -> None:
    sent: list[tuple[str, str]] = []

    async def send(request: httpx2.Request) -> httpx2.Response:
        sent.append((request.method, str(request.url)))
        return await client.send(request)

    result: CheckResult = await check_entry(entry, send)
    assert result.verdict in ("still impossible", "may be possible now"), result
    # Nothing was written to the service: the initialize first, then GETs alone.
    assert sent[0][0] == "POST" and all(method == "GET" for method, _ in sent[1:]), sent
