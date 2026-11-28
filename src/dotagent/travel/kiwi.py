"""The public Kiwi.com flight-search MCP, with its search response validated at the edge."""

import asyncio
from datetime import date, datetime
from typing import Annotated, Literal, Self
from urllib.parse import urlsplit

import httpx2
from mcp import Client, MCPError
from mcp.client.streamable_http import StreamableHTTPError, streamable_http_client
from mcp.types import CallToolResult, TextContent
from pydantic import Field, StringConstraints, TypeAdapter, ValidationError, field_validator, model_validator

from dotagent.connectors.types import ProviderAnswer
from dotagent.core.errors import ToolExecutionError
from dotagent.core.logs import get_logger
from dotagent.core.types import FrozenModel, JsonObject

KIWI_NAME: str = "Kiwi.com"
KIWI_ENDPOINT: str = "https://mcp.kiwi.com"
_SEARCH: str = "search-flight"
_TRANSPORT_ERRORS: tuple[type[Exception], ...] = (httpx2.TransportError, StreamableHTTPError, TimeoutError)
_CONNECTION_ERRORS: tuple[type[Exception], ...] = (*_TRANSPORT_ERRORS, ExceptionGroup)
log = get_logger(__name__)

type Airport = Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")]
type Currency = Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")]
type Cabin = Literal["M", "W", "C", "F"]


class FlightQuery(FrozenModel):
    origin: Airport
    destination: Airport
    departure: date
    returning: date | None = None
    adults: int = Field(default=1, ge=1, le=9)
    checked_bags_per_adult: int = Field(default=0, ge=0, le=2)
    cabin: Cabin = "M"
    currency: Currency = "EUR"

    @model_validator(mode="after")
    def check_route(self) -> Self:
        if self.origin == self.destination:
            raise ValueError("origin and destination must differ")
        if self.returning is not None and self.returning < self.departure:
            raise ValueError("return date must be on or after departure")
        return self


class Baggage(ProviderAnswer):
    personal_item: int = Field(alias="personalItem", strict=True, ge=0, le=99)
    cabin_bag: int = Field(alias="cabinBag", strict=True, ge=0, le=99)
    checked_bag: int = Field(alias="checkedBag", strict=True, ge=0, le=99)


class Leg(ProviderAnswer):
    route: tuple[Airport, ...] = Field(min_length=2, max_length=8)
    departure: datetime = Field(alias="departureTime")


class Offer(ProviderAnswer):
    price: float = Field(strict=True, gt=0, le=1e9, allow_inf_nan=False)
    url: str = Field(alias="bookingUrl", max_length=2000)
    baggage: Baggage
    outbound: Leg
    inbound: Leg | None

    @field_validator("url")
    @classmethod
    def provider_link(cls, url: str) -> str:
        if any(char.isspace() or ord(char) < 32 or char == "\\" for char in url):
            raise ValueError("invalid whitespace or control character in Kiwi.com offer link")
        parts = urlsplit(url)
        if parts.scheme != "https" or parts.netloc not in {"kiwi.com", "www.kiwi.com"} or not parts.path.strip("/"):
            raise ValueError("expected a Kiwi.com HTTPS offer link")
        return url


class SearchResult(ProviderAnswer):
    currency: Currency
    offers: tuple[Offer, ...] = Field(alias="itineraries", max_length=100)


_SEARCH_RESULT: TypeAdapter[SearchResult] = TypeAdapter(SearchResult)


def provider_arguments(query: FlightQuery) -> JsonObject:
    """Translate fixed dates and an adult party with the same hold-bag allowance per traveller."""
    arguments: JsonObject = {
        "flyFrom": query.origin,
        "flyTo": query.destination,
        "departureDate": query.departure.strftime("%d/%m/%Y"),
        "adults": query.adults,
        "adults_hold_bags": [query.checked_bags_per_adult for _ in range(query.adults)],
        "cabinClass": query.cabin,
        "currency": query.currency,
    }
    if query.returning is not None:
        arguments["returnDate"] = query.returning.strftime("%d/%m/%Y")
    return arguments


def _match_leg(leg: Leg, origin: Airport, destination: Airport, day: date) -> bool:
    return leg.route[0] == origin and leg.route[-1] == destination and leg.departure.date() == day


def _matches(offer: Offer, query: FlightQuery) -> bool:
    if not _match_leg(offer.outbound, query.origin, query.destination, query.departure):
        return False
    if offer.baggage.checked_bag < query.adults * query.checked_bags_per_adult:
        return False
    if query.returning is None:
        return offer.inbound is None
    return offer.inbound is not None and _match_leg(offer.inbound, query.destination, query.origin, query.returning)


def parse_search(answer: CallToolResult, query: FlightQuery) -> SearchResult:
    """Keep only the requested airports, dates and bags. Treat schema drift as an error."""
    context: JsonObject = {"provider": KIWI_NAME, "route": f"{query.origin}-{query.destination}"}
    if answer.is_error:
        raise ToolExecutionError("Kiwi.com reported a flight search error", context)
    try:
        if answer.structured_content is not None:
            result = _SEARCH_RESULT.validate_python(answer.structured_content)
        else:
            text = next((item.text for item in answer.content if isinstance(item, TextContent)), None)
            if text is None:
                raise ToolExecutionError("Kiwi.com returned no flight-search data", context)
            result = _SEARCH_RESULT.validate_json(text)
    except ValidationError as error:
        # Error locations identify schema drift. Raw input could carry instructions or private data.
        raise ToolExecutionError(
            "Kiwi.com returned an invalid flight-search response",
            {**context, "fields": [".".join(map(str, issue["loc"])) for issue in error.errors()[:5]]},
        ) from error
    if result.currency != query.currency:
        raise ToolExecutionError(
            "Kiwi.com returned a different currency",
            {**context, "requested": query.currency, "received": result.currency},
        )
    matching: tuple[Offer, ...] = tuple(offer for offer in result.offers if _matches(offer, query))
    if result.offers and not matching:
        raise ToolExecutionError("Kiwi.com returned no offers matching the exact route, dates and bags", context)
    return result.model_copy(update={"offers": tuple(sorted(matching, key=lambda offer: offer.price))})


async def _request(arguments: JsonObject) -> CallToolResult:
    async with (
        httpx2.AsyncClient(timeout=8.0, follow_redirects=False, trust_env=False) as http,
        Client(streamable_http_client(KIWI_ENDPOINT, http_client=http), mode="auto") as client,
    ):
        return await client.call_tool(_SEARCH, arguments, read_timeout_seconds=8.0)


async def search_flights(query: FlightQuery) -> SearchResult:
    """Call the single read-only search method, retrying one transport failure with backoff."""
    arguments: JsonObject = provider_arguments(query)
    for delay in (0.5, 0.0):
        try:
            async with asyncio.timeout(12):
                return parse_search(await _request(arguments), query)
        except _CONNECTION_ERRORS as error:
            if isinstance(error, ExceptionGroup):
                # The MCP client's task group can nest connection failures. Leave failures with unrelated causes
                # intact rather than retrying a request whose failure was not purely a transport problem.
                _, other = error.split(_TRANSPORT_ERRORS)
                if other is not None:
                    raise
            log.warning(
                "kiwi_flight_search_failed", route=f"{query.origin}-{query.destination}", error=type(error).__name__
            )
            if delay == 0:
                raise ToolExecutionError(
                    "Kiwi.com flight search could not be reached",
                    {"endpoint": KIWI_ENDPOINT, "arguments": arguments, "error": type(error).__name__},
                ) from error
            await asyncio.sleep(delay)
        except MCPError as error:
            raise ToolExecutionError(
                "Kiwi.com refused the flight search",
                {"endpoint": KIWI_ENDPOINT, "arguments": arguments, "code": error.code},
            ) from error
        except httpx2.HTTPStatusError as error:
            raise ToolExecutionError(
                "Kiwi.com refused the HTTP request for flight search",
                {"endpoint": KIWI_ENDPOINT, "arguments": arguments, "status": error.response.status_code},
            ) from error
    raise AssertionError("the final flight request either returned or raised")
