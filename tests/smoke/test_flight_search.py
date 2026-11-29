"""A scripted conversation reads a fixture and emits the carousel payload used on web and DotNext."""

import asyncio
from pathlib import Path

import pytest
from mcp.types import CallToolResult, TextContent

from dotagent.agent.manager import RunManager
from dotagent.config import load_default_config
from dotagent.core.types import JsonObject
from dotagent.evals.runner import SCRIPTED_MODEL, eval_config, eval_environment, scratch_home
from dotagent.evals.scripted import ScriptedProvider
from dotagent.evals.types import ScriptedCall, ScriptedTurn
from dotagent.llm.router import parse_model_ref
from dotagent.runtime import close_runtime, open_runtime
from dotagent.tools.cards import CARDS_EVENT, CardsShown, Products
from dotagent.tools.shell import read_login_env
from dotagent.travel import kiwi

_FIXTURE: Path = Path(__file__).resolve().parents[1] / "fixtures" / "travel" / "kiwi_flights.json"


@pytest.mark.asyncio
async def test_a_flight_search_keeps_the_provider_quotes_in_chat(monkeypatch: pytest.MonkeyPatch) -> None:
    async def kiwi_response(arguments: JsonObject) -> CallToolResult:
        assert arguments["flyFrom"] == "OUL"
        assert arguments["adults_hold_bags"] == [1, 1]
        response: str = await asyncio.to_thread(_FIXTURE.read_text, encoding="utf-8")
        return CallToolResult(content=[TextContent(type="text", text=response)])

    monkeypatch.setattr(kiwi, "_request", kiwi_response)
    call = ScriptedCall(
        tool="search_flights",
        arguments={
            "flight": {
                "origin": "OUL",
                "destination": "HEL",
                "departure": "2030-01-02",
                "returning": "2030-01-03",
                "adults": 2,
                "checked_bags_per_adult": 1,
            }
        },
    )
    turns: list[ScriptedTurn] = [
        ScriptedTurn(text="", calls=(call,)),
        ScriptedTurn(
            text="", calls=(ScriptedCall(tool="finish", arguments={"answer": "Quotes are above.", "success": True}),)
        ),
    ]
    provider: str = parse_model_ref(SCRIPTED_MODEL).provider
    with scratch_home() as home, eval_environment(home, {}):
        runtime = await open_runtime(eval_config(load_default_config()), await read_login_env(10.0, ()))
        manager = RunManager(runtime)
        try:
            await runtime.router.register(provider, ScriptedProvider(provider, turns))
            run = await manager.start(
                "Find Oulu–Helsinki flights for two adults.",
                "task",
                SCRIPTED_MODEL,
                None,
                "ui",
                None,
                None,
                "standard",
                None,
                "yolo",
                False,
                (),
            )
            async with asyncio.timeout(30):
                await manager.wait(run.id)
            (event,) = await runtime.store.events_of_kind(run.id, CARDS_EVENT, 5)
        finally:
            await manager.shutdown()
            await close_runtime(runtime)
    (card,) = CardsShown.model_validate(event.data).cards
    assert isinstance(card, Products)
    assert card.title.startswith("Flight quotes") and card.title.endswith("UTC")
    assert [item.price for item in card.items] == [88.5, 102.8]
    assert card.items[0].store == "Kiwi.com"
    assert card.items[0].currency == "EUR"
    assert card.items[0].url == "https://kiwi.com/u/fixture-cheapest"
    assert card.items[0].note is not None and "2 hold" in card.items[0].note
