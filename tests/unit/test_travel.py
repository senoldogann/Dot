"""Flight search preserves the provider's quote and rejects untrusted links and mismatched fares."""

from datetime import date
from pathlib import Path

import pytest
from httpx2 import ConnectError
from mcp.types import CallToolResult, TextContent

from dotagent.core.errors import ToolExecutionError
from dotagent.core.types import JsonObject
from dotagent.travel import kiwi
from dotagent.travel.kiwi import FlightQuery, SearchResult, parse_search, provider_arguments

FIXTURE: Path = Path(__file__).resolve().parents[1] / "fixtures" / "travel" / "kiwi_flights.json"
QUERY: FlightQuery = FlightQuery(
    origin="OUL",
    destination="HEL",
    departure=date(2030, 1, 2),
    returning=date(2030, 1, 3),
    adults=2,
    checked_bags_per_adult=1,
)


def test_exact_search_keeps_only_fares_with_requested_bags_in_price_order() -> None:
    arguments = provider_arguments(QUERY)
    assert arguments == {
        "flyFrom": "OUL",
        "flyTo": "HEL",
        "departureDate": "02/01/2030",
        "returnDate": "03/01/2030",
        "adults": 2,
        "adults_hold_bags": [1, 1],
        "cabinClass": "M",
        "currency": "EUR",
    }
    result: SearchResult = parse_search(
        CallToolResult(content=[TextContent(type="text", text=FIXTURE.read_text())]),
        QUERY,
    )
    assert result.currency == "EUR"
    assert [offer.price for offer in result.offers] == [88.5, 102.8]
    assert result.offers[0].url == "https://kiwi.com/u/fixture-cheapest"


@pytest.mark.parametrize(
    ("before", "after", "message"),
    [
        ('"EUR"', '"USD"', "different currency"),
        ("https://kiwi.com/", "https://kiwi.com@wrong.example/", "invalid flight-search response"),
        ("https://kiwi.com/", "https://kiwi.com.evil.example/", "invalid flight-search response"),
        ("2030-01-03T", "2030-01-04T", "no offers matching"),
        ('"price": 88.5', '"price": 0', "invalid flight-search response"),
    ],
)
def test_mismatched_or_malformed_responses_cannot_be_shown(before: str, after: str, message: str) -> None:
    text: str = FIXTURE.read_text().replace(before, after)
    with pytest.raises(ToolExecutionError, match=message):
        parse_search(CallToolResult(content=[TextContent(type="text", text=text)]), QUERY)


@pytest.mark.asyncio
async def test_a_grouped_connection_failure_is_retried_and_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    grouped: ExceptionGroup = ExceptionGroup(
        "MCP session", [ExceptionGroup("HTTP transport", [ConnectError("connection refused")])]
    )
    requests: list[JsonObject] = []

    async def unreachable(arguments: JsonObject) -> CallToolResult:
        requests.append(arguments)
        raise grouped

    monkeypatch.setattr(kiwi, "_request", unreachable)
    with pytest.raises(ToolExecutionError, match="could not be reached") as failure:
        await kiwi.search_flights(QUERY)
    arguments = provider_arguments(QUERY)
    assert requests == [arguments, arguments]
    assert failure.value.__cause__ is grouped
