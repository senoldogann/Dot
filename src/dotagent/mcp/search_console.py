"""A local MCP adapter for the read-only Search Console Search Analytics API."""

import asyncio
import os
import shutil
import subprocess
from datetime import date, datetime
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import quote, urlsplit
from zoneinfo import ZoneInfo

import httpx
from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations
from pydantic import Field

from dotagent.connectors.http import read_answer, refused, wait_asked
from dotagent.connectors.types import ProviderAnswer
from dotagent.core.errors import AccountApiError, ConfigError
from dotagent.core.retry import RetryPolicy, retry_async
from dotagent.core.types import FrozenModel

_NAME = "Google Search Console"
_BASE = "https://www.googleapis.com/webmasters/v3"
_SCOPE = "https://www.googleapis.com/auth/webmasters.readonly"
_RETRY = RetryPolicy(attempts=3, base_delay_s=0.5, max_delay_s=5.0, deadline_s=20.0)
type Grouping = Literal["total", "query", "page"]


class SearchQuery(FrozenModel):
    """The exact Search Analytics request, including the fixed web and final-data filters."""

    startDate: date
    endDate: date
    dimensions: tuple[Literal["query", "page"], ...]
    rowLimit: int
    type: Literal["web"] = "web"
    dataState: Literal["final"] = "final"


class SearchRow(FrozenModel):
    keys: tuple[str, ...] = ()
    clicks: float
    impressions: float
    ctr: float
    position: float


class SearchResult(ProviderAnswer):
    # Search Console omits rows when a successful query has none.
    rows: tuple[SearchRow, ...] = ()


class SearchReport(FrozenModel):
    property: str
    method: Literal["searchAnalytics.query"] = "searchAnalytics.query"
    time_zone: Literal["America/Los_Angeles"] = "America/Los_Angeles"
    request: SearchQuery
    rows: tuple[SearchRow, ...]


def search_request(site: str, start: date, end: date, grouping: Grouping, limit: int, today: date) -> SearchQuery:
    """Validate the property and closed reporting period before obtaining credentials."""
    parts = urlsplit(site)
    if site.startswith("sc-domain:"):
        domain = site.removeprefix("sc-domain:")
        if not domain or any(char.isspace() or char in "/:?#@" for char in domain):
            raise ValueError("Use the exact Search Console domain property, such as sc-domain:example.com.")
    elif parts.scheme not in ("http", "https") or not parts.hostname or parts.username or parts.password:
        raise ValueError("Use the exact Search Console URL-prefix property, such as https://www.example.com/.")
    if parts.query or parts.fragment or any(char.isspace() for char in site):
        raise ValueError("A Search Console property cannot contain a query, fragment or whitespace.")
    if start > end or end >= today:
        raise ValueError("Use an inclusive date range ending before today in the Search Console Pacific time zone.")
    return SearchQuery(
        startDate=start, endDate=end, dimensions=() if grouping == "total" else (grouping,), rowLimit=limit
    )


def _read_token() -> str:
    """Ask the installed Google Cloud CLI for a short-lived token without forwarding its output to MCP logs."""
    try:
        result = subprocess.run(
            ["gcloud", "auth", "application-default", "print-access-token", f"--scopes={_SCOPE}", "--quiet"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise AccountApiError(f"{_NAME} could not run Google Cloud CLI", {"error": type(error).__name__}) from None
    token = result.stdout.strip()
    if result.returncode or not token or any(char.isspace() for char in token):
        raise AccountApiError(
            f"{_NAME} could not obtain an access token. Renew the connector's ADC using the setup instructions.",
            {"exit_status": result.returncode},
        )
    return token


def _can_retry(error: Exception) -> bool:
    return isinstance(error, httpx.TransportError) or (
        isinstance(error, httpx.HTTPStatusError) and error.response.status_code in (429, 500, 502, 503, 504)
    )


def _retry_wait(error: Exception) -> float | None:
    return wait_asked(error.response) if isinstance(error, httpx.HTTPStatusError) else None


async def query_search_analytics(client: httpx.AsyncClient, site: str, query: SearchQuery, token: str) -> SearchReport:
    """Use Google's read endpoint and return its rows together with the request that produced them."""
    url = f"{_BASE}/sites/{quote(site, safe='')}/searchAnalytics/query"

    async def once() -> httpx.Response:
        response = await client.post(
            url, json=query.model_dump(mode="json"), headers={"Authorization": f"Bearer {token}"}
        )
        return response.raise_for_status()

    try:
        response = await retry_async(once, _can_retry, _retry_wait, _RETRY, "search_console_query")
    except httpx.HTTPStatusError as error:
        raise refused(_NAME, url, error.response) from None
    except httpx.TransportError as error:
        raise AccountApiError(f"{_NAME} could not be reached", {"site": site, "error": type(error).__name__}) from None
    try:
        answer = response.json()
    except ValueError:
        raise AccountApiError(f"{_NAME} returned invalid JSON", {"site": site}) from None
    return SearchReport(property=site, request=query, rows=read_answer(SearchResult, answer, _NAME, url).rows)


server = MCPServer("google-search-console")


@server.tool(annotations=ToolAnnotations(read_only_hint=True, destructive_hint=False))
async def search_analytics(
    site: str,
    start_date: date,
    end_date: date,
    grouping: Grouping,
    limit: Annotated[int, Field(ge=1, le=100)],
) -> SearchReport:
    """Read final Google web search data for the exact Search Console property and inclusive dates in Pacific time.

    Use total for property-level clicks and impressions, or query or page for the top rows by clicks. Summing top
    rows does not give property totals. The response includes the property and exact source query.
    """
    today = datetime.now(ZoneInfo("America/Los_Angeles")).date()
    query = search_request(site, start_date, end_date, grouping, limit, today)
    token = await asyncio.to_thread(_read_token)
    async with httpx.AsyncClient(timeout=10, follow_redirects=False, trust_env=False) as client:
        return await query_search_analytics(client, site, query, token)


if __name__ == "__main__":
    adc = Path(os.environ["GOOGLE_APPLICATION_CREDENTIALS"])
    if not adc.is_absolute() or not adc.is_file() or shutil.which("gcloud") is None:
        raise ConfigError("Search Console requires Google Cloud CLI and the absolute path to an existing ADC file", {})
    server.run()
