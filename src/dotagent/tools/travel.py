"""Find flights and show the provider's quotes directly in the conversation."""

import secrets
from datetime import UTC, datetime

from pydantic import JsonValue

from dotagent.browser.snapshot import fence_untrusted
from dotagent.core.errors import ToolInputError
from dotagent.core.jsonutil import dumps_compact
from dotagent.core.types import JsonObject
from dotagent.policy.types import ActionInfo
from dotagent.tools.base import ALL_MODES, RegisteredTool, ToolArgs, ToolResult, make_tool, mark_untrusted, ok
from dotagent.tools.cards import Products, ShownProduct, emit_cards
from dotagent.tools.context import ToolContext
from dotagent.tools.web import checked_address
from dotagent.travel.kiwi import KIWI_ENDPOINT, KIWI_NAME, FlightQuery, Leg, Offer, SearchResult, search_flights

FLIGHT_SEARCH_TOOL: str = "search_flights"
_MAX_OFFERS: int = 5


class FlightSearchArgs(ToolArgs):
    flight: FlightQuery


def _time_and_route(leg: Leg) -> str:
    return f"{' → '.join(leg.route)} {leg.departure:%d %b %H:%M}"


def _tile(offer: Offer, currency: str) -> ShownProduct:
    title: str = _time_and_route(offer.outbound)
    if offer.inbound is not None:
        title = f"{title} / {_time_and_route(offer.inbound)}"
    bags = offer.baggage
    return ShownProduct(
        title=title,
        price=offer.price,
        currency=currency,
        store=KIWI_NAME,
        url=offer.url,
        image=None,
        store_icon=None,
        note=(
            f"Bags: {bags.personal_item} personal, {bags.cabin_bag} cabin, {bags.checked_bag} hold. Terms at Kiwi.com."
        ),
    )


def _classify(args: FlightSearchArgs, ctx: ToolContext) -> ActionInfo:
    query: FlightQuery = args.flight
    endpoint, flags = checked_address(KIWI_ENDPOINT, ctx.runtime.config)
    return ActionInfo(
        tool=FLIGHT_SEARCH_TOOL,
        kind="mcp_read",
        risk="low",
        target=endpoint,
        flags=flags,
        summary=f"Search Kiwi.com for {query.origin} → {query.destination} departing {query.departure}",
        body=dumps_compact(query.model_dump(mode="json")),
    )


async def _run(args: FlightSearchArgs, ctx: ToolContext) -> ToolResult:
    if ctx.unattended:
        raise ToolInputError("Kiwi.com flight search is available for on-demand searches", {"provider": KIWI_NAME})
    if args.flight.departure < datetime.now(UTC).date():
        raise ToolInputError("enter a departure date today or later", {"departure": args.flight.departure.isoformat()})
    found: SearchResult = await search_flights(args.flight)
    checked_at: datetime = datetime.now(UTC)
    if not found.offers:
        return ok("Kiwi.com found no matching flight offers.")
    items: tuple[ShownProduct, ...] = tuple(_tile(offer, found.currency) for offer in found.offers[:_MAX_OFFERS])
    card: Products[ShownProduct] = Products[ShownProduct](
        kind="products",
        title=f"Flight quotes · {checked_at:%Y-%m-%d %H:%M} UTC",
        items=items,
    )
    await emit_cards((card,), ctx)
    details: list[JsonValue] = [item.model_dump(mode="json", exclude={"image", "store_icon"}) for item in items]
    data: JsonObject = {"checked_at": checked_at.isoformat(), "offers": details}
    return mark_untrusted(
        ok(
            "Flight cards shown. Prices are Kiwi.com quotes for the party. "
            "Confirm additional fees, baggage limits and change/cancellation terms on Kiwi.com. "
            "Departure times are local.\n" + fence_untrusted(KIWI_ENDPOINT, dumps_compact(data), secrets.token_hex(8))
        )
    )


def build_flight_search_tool() -> RegisteredTool:
    return make_tool(
        name=FLIGHT_SEARCH_TOOL,
        description=(
            "Search and show Kiwi.com flight quotes on demand. Use uppercase IATA codes and ISO dates. "
            "Adults only. Cabin M economy, W premium economy, C business, F first. "
            "Quote includes the listed baggage. The owner opens Kiwi.com for final price and fare terms."
        ),
        args_model=FlightSearchArgs,
        modes=ALL_MODES,
        parallel_safe=False,
        timeout_s=27.0,
        classify=_classify,
        run=_run,
    )
