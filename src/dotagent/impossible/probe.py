"""The checks ``dotx impossible check`` runs again for the entries of IMPOSSIBLE.md (item 2484).

An MCP server's entry (``mcp-sign-in``) is opened by Dot's own sign-in client: the MCP library's ``OAuthClientProvider``
with the client metadata Dot registers with (:mod:`dotagent.mcp.signin`) and a storage that holds nothing, so it signs
in from the start. The check sends what that client sends, in its order: the ``initialize`` Dot opens a server with,
without a token, then the GETs of the sign-in's metadata (the protected resource's, then its authorization server's),
through the library's own discovery and its own checks of what it read. It stops at the first request after the
``initialize`` that is not a GET, the registration, and does not send it: nothing is registered or written on any
service. What the library stops on, or metadata that offers no registration, is still impossible; a registration that
would be the next request, or a server that answers without a sign-in, may be possible now, which only a Sign in in
Settings › Connect apps proves. An entry that needs a model, the owner or a sign-in in a browser (``skip``) is not
run."""

from collections import Counter
from collections.abc import Awaitable, Callable
from typing import Literal

import httpx2
from mcp.client.auth import OAuthFlowError
from mcp.client.auth.oauth2 import OAuthClientProvider
from mcp.shared.auth import AuthorizationCodeResult, OAuthClientInformationFull, OAuthMetadata, OAuthToken

from dotagent.core.logs import get_logger
from dotagent.core.types import FrozenModel
from dotagent.impossible.entries import ImpossibleEntry, ImpossibleError, McpSignInCheck, SkipCheck
from dotagent.mcp.signin import DotOAuthClientProvider, callback_address, client_metadata

log = get_logger(__name__)

type Verdict = Literal["still impossible", "may be possible now", "skipped", "failed"]
type Send = Callable[[httpx2.Request], Awaitable[httpx2.Response]]

_VERDICTS: tuple[Verdict, ...] = ("still impossible", "may be possible now", "skipped", "failed")
_PROTOCOL_VERSION: str = "2025-06-18"
_INITIALIZE: dict[str, object] = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": _PROTOCOL_VERSION,
        "capabilities": {},
        "clientInfo": {"name": "dot-impossible-check", "version": "0"},
    },
}
_INITIALIZE_HEADERS: dict[str, str] = {
    "Accept": "application/json, text/event-stream",
    "Content-Type": "application/json",
    "MCP-Protocol-Version": _PROTOCOL_VERSION,
}
# The client metadata names a callback address; the registration that would carry it is never sent.
_CALLBACK: str = callback_address("http://127.0.0.1")


class CheckResult(FrozenModel):
    """What the check of one entry found: its verdict and, in words, why."""

    id: str
    verdict: Verdict
    detail: str


class _NothingKept:
    """The library's token storage, holding no token and no client, so that its flow signs in from the start. The flow
    is stopped before it registers, so nothing is ever kept."""

    async def get_tokens(self) -> OAuthToken | None:
        return None

    async def set_tokens(self, tokens: OAuthToken) -> None:
        raise ImpossibleError("the check of a sign-in was handed a token, which it never asks for", {})

    async def get_client_info(self) -> OAuthClientInformationFull | None:
        return None

    async def set_client_info(self, client_info: OAuthClientInformationFull) -> None:
        raise ImpossibleError("the check of a sign-in was handed a client, which it never registers", {})


async def _never_redirect(url: str) -> None:
    raise ImpossibleError("the check of a sign-in reached the sign-in page, which it never opens", {"url": url})


async def _never_called_back() -> AuthorizationCodeResult:
    raise ImpossibleError("the check of a sign-in waited for a sign-in, which it never makes", {})


def _no_registration(issuer: str, metadata: OAuthMetadata) -> str:
    if metadata.client_id_metadata_document_supported:
        return (
            f"its authorization server {issuer} offers no dynamic client registration; it takes a client ID metadata "
            "document instead, which Dot does not publish"
        )
    return f"its authorization server {issuer} offers no dynamic client registration"


def _where_it_stopped(url: str, provider: OAuthClientProvider, held: httpx2.Request) -> tuple[Verdict, str]:
    """The verdict once the flow asks for ``held``, the first request after the initialize that is not a GET."""
    metadata: OAuthMetadata | None = provider.context.oauth_metadata
    if metadata is None:
        return (
            "still impossible",
            f"no authorization server metadata for {url}: the MCP library would register at {held.url} on a guess",
        )
    issuer: str = str(metadata.issuer)
    if metadata.registration_endpoint is None:
        return "still impossible", _no_registration(issuer, metadata)
    return (
        "may be possible now",
        f"its authorization server {issuer} offers registration at {metadata.registration_endpoint}, the next request, "
        "which the check does not send: try Sign in in Settings › Connect apps",
    )


async def probe_mcp_sign_in(url: str, send: Send) -> tuple[Verdict, str]:
    """Run Dot's sign-in to the MCP server at ``url`` up to its registration, with ``send`` making each request."""
    provider: OAuthClientProvider = DotOAuthClientProvider(
        server_url=url,
        client_metadata=client_metadata(_CALLBACK),
        storage=_NothingKept(),
        redirect_handler=_never_redirect,
        callback_handler=_never_called_back,
    )
    opening: httpx2.Request = httpx2.Request("POST", url, headers=_INITIALIZE_HEADERS, json=_INITIALIZE)
    flow = provider.async_auth_flow(opening)
    answer: httpx2.Response | None = None
    try:
        outgoing: httpx2.Request = await flow.__anext__()
        while outgoing is opening or outgoing.method == "GET":
            answer = await send(outgoing)
            outgoing = await flow.asend(answer)
    except StopAsyncIteration:
        # The flow signs in on a 401 alone and lets any other answer of the initialize through as it is.
        if answer is not None and answer.is_success:
            return "may be possible now", f"{url} answered Dot's initialize without a sign-in"
        status: int | None = None if answer is None else answer.status_code
        return "still impossible", f"{url} answered Dot's initialize with {status}, neither an answer nor a sign-in"
    except OAuthFlowError as exc:
        return "still impossible", f"the MCP library stops Dot's sign-in: {exc}"
    finally:
        await flow.aclose()
    return _where_it_stopped(url, provider, outgoing)


async def check_entry(entry: ImpossibleEntry, send: Send) -> CheckResult:
    """Run ``entry``'s check again. A request that could not be made ends it as failed, with the error."""
    match entry.check:
        case SkipCheck(reason=reason):
            return CheckResult(id=entry.id, verdict="skipped", detail=reason)
        case McpSignInCheck(url=url):
            try:
                verdict, detail = await probe_mcp_sign_in(url, send)
            except httpx2.TransportError as exc:
                log.warning("impossible_check_unreachable", entry=entry.id, url=url, error=repr(exc))
                return CheckResult(id=entry.id, verdict="failed", detail=f"{url} could not be reached: {exc!r}")
            return CheckResult(id=entry.id, verdict=verdict, detail=detail)


def select_entries(entries: tuple[ImpossibleEntry, ...], entry_id: str | None) -> tuple[ImpossibleEntry, ...]:
    """Every entry, or the one ``entry_id`` names."""
    if entry_id is None:
        return entries
    chosen: tuple[ImpossibleEntry, ...] = tuple(entry for entry in entries if entry.id == entry_id)
    if not chosen:
        raise ImpossibleError(
            "IMPOSSIBLE.md has no entry of that id", {"id": entry_id, "ids": [entry.id for entry in entries]}
        )
    return chosen


def render_results(results: tuple[CheckResult, ...]) -> list[str]:
    """A line per entry, its id, verdict and why, then the count of each verdict."""
    width: int = max((len(result.id) for result in results), default=0)
    lines: list[str] = [f"{result.id:<{width}}  {result.verdict:<19}  {result.detail}" for result in results]
    counts: Counter[Verdict] = Counter(result.verdict for result in results)
    tally: str = ", ".join(f"{counts[verdict]} {verdict}" for verdict in _VERDICTS)
    return [*lines, f"{len(results)} entries: {tally}"]
