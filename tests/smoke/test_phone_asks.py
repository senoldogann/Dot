"""The Dot Next app's calendars and location (item 2051), on a served daemon with a fake phone: the phone
holds ``GET /api/phone/asks/next`` open and answers at ``POST /api/phone/asks/{id}``, and the tools read what it
answered. Only a paired phone's own key takes asks; with no phone open the tool says so at once (a run is offered
the tools only while one is open, item 2127, tests/smoke/test_withheld_tools.py). No network and no model service is
used."""

import asyncio
import time
from pathlib import Path

import httpx
import pytest
from phone_stand_ins import MAC, own_home_of, pair_phone, served

from dotagent.agent.verify import new_facts
from dotagent.core.errors import ToolExecutionError
from dotagent.core.paths import phones_path, workspace_dir
from dotagent.core.types import JsonObject
from dotagent.phone.asks import PhoneAnswerUnreadable
from dotagent.policy.types import ActionInfo
from dotagent.runtime import Runtime
from dotagent.server.phones import any_paired
from dotagent.tools.base import ToolResult
from dotagent.tools.context import ToolContext

pytestmark = pytest.mark.asyncio


@pytest.fixture
def own_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    return own_home_of(tmp_path, monkeypatch)


class _Gate:
    """Stands in for the run gate (which the loop asks before a call runs): keeps each call's action as the tool
    classified it."""

    def __init__(self) -> None:
        self.shown: list[ActionInfo] = []

    async def authorize(self, info: ActionInfo) -> str:
        return ""

    def add_instruction(self, text: str) -> None:
        return None


async def _call(runtime: Runtime, gate: _Gate, name: str, arguments: JsonObject) -> ToolResult:
    ctx: ToolContext = ToolContext(
        runtime=runtime,
        browser=runtime.browser,
        run_id="phone-asks-test",
        agent_id=None,
        thread_id="phone-asks-test",
        mode="task",
        approvals="ask",
        questions="wait",
        workspace=workspace_dir(),
        gate=gate,
        cancel=asyncio.Event(),
        output_chars=runtime.config.agent.tool_output_chars,
        facts=new_facts,
    )
    prepared = await runtime.registry.tools[name].prepare(arguments, ctx)
    gate.shown.append(prepared.action)
    return await prepared.run(ctx)


async def _phone_answers(client: httpx.AsyncClient, key: dict[str, str], answer: JsonObject) -> JsonObject:
    """The fake phone: waits for one ask, answers it with ``answer`` and gives the ask back."""
    while True:
        polled: httpx.Response = await client.get("/phone/asks/next", headers=key)
        assert polled.status_code in (200, 204), polled.text
        if polled.status_code == 200:
            break
    ask: JsonObject = polled.json()
    answered: httpx.Response = await client.post(f"/phone/asks/{ask['id']}", json={"answer": answer}, headers=key)
    assert answered.status_code == 204, answered.text
    return ask


async def _open(runtime: Runtime, phone: asyncio.Future[JsonObject]) -> None:
    """Wait until the fake phone's first request reached the daemon, as Dot Next's has once it is open."""
    async with asyncio.timeout(5.0):
        while runtime.phone_link.present() is None:
            assert not phone.done(), phone
            await asyncio.sleep(0.01)


async def test_the_phone_answers_the_tools_while_dot_next_is_open(own_home: Path) -> None:
    async with served(own_home) as (client, _, runtime):
        assert not await asyncio.to_thread(any_paired, phones_path()), "no phone is paired yet"
        _, phone = await pair_phone(client)
        assert await asyncio.to_thread(any_paired, phones_path())
        gate = _Gate()

        # The Mac's token is no phone: an ask is one phone's.
        refused: httpx.Response = await client.get("/phone/asks/next", headers=MAC)
        assert refused.status_code == 403, refused.text

        # No phone holds Dot Next open: the tool says so at once, in words a run reads.
        began: float = time.monotonic()
        with pytest.raises(ToolExecutionError, match="only while it is open"):
            await _call(runtime, gate, "phone_location", {})
        assert time.monotonic() - began < 2.0

        here: JsonObject = {
            "kind": "location",
            "latitude": 41.0,
            "longitude": 29.0,
            "accuracy_m": 12.0,
            "at": "2026-11-28T11:00:00Z",
        }
        phone_side = asyncio.ensure_future(_phone_answers(client, phone, here))
        await _open(runtime, phone_side)
        located: ToolResult = await _call(runtime, gate, "phone_location", {})
        location_ask: JsonObject = await phone_side
        assert location_ask["kind"] == "location" and "41.00000,29.00000" in located.text
        assert (gate.shown[-1].kind, gate.shown[-1].target) == ("read", "iPhone")
        gone: httpx.Response = await client.post(
            f"/phone/asks/{location_ask['id']}", json={"answer": here}, headers=phone
        )
        assert gone.status_code == 404, "an ask answered once takes no second answer"

        # An answer whose times cannot be read is refused at the door, and the run is told at once (not after 75 s).
        polling = asyncio.ensure_future(client.get("/phone/asks/next", headers=phone))
        reading = asyncio.ensure_future(
            _call(runtime, gate, "phone_calendar_events", {"start": "2026-11-28", "end": "2026-11-29"})
        )
        bad_id: str = str((await polling).json()["id"])
        bad_event: JsonObject = {
            "id": "EK-9",
            "title": "x",
            "start": "2026-11-28T09:00:00+00:00",
            "end": "2026-11-29",
            "all_day": True,
            "location": "",
            "notes": "",
            "calendar": "",
            "organizer": "",
        }
        bad: httpx.Response = await client.post(
            f"/phone/asks/{bad_id}",
            json={"answer": {"kind": "events", "events": [bad_event], "more": False}},
            headers=phone,
        )
        assert bad.status_code == 422, bad.text
        began = time.monotonic()
        with pytest.raises(PhoneAnswerUnreadable, match="could not be read"):
            await reading
        assert time.monotonic() - began < 2.0
        late: httpx.Response = await client.post(
            f"/phone/asks/{bad_id}", json={"answer": {"kind": "events", "events": [], "more": False}}, headers=phone
        )
        assert late.status_code == 404, "the run no longer waits"

        events: JsonObject = {
            "kind": "events",
            "events": [
                {
                    "id": "EK-2",
                    "title": "Standup",
                    "start": "2026-11-28T09:00:00+00:00",
                    "end": "2026-11-28T09:15:00+00:00",
                    "all_day": False,
                    "location": "",
                    "notes": "",
                    "calendar": "Work",
                    "organizer": "",
                }
            ],
            "more": False,
        }
        phone_side = asyncio.ensure_future(_phone_answers(client, phone, events))
        read: ToolResult = await _call(
            runtime, gate, "phone_calendar_events", {"start": "2026-11-28", "end": "2026-11-29"}
        )
        assert (await phone_side)["kind"] == "calendar_events"
        assert read.untrusted and "Standup" in read.text and "<account_content" in read.text
        assert gate.shown[-1].kind == "read"

        # A refusal reaches the run with where the owner allows it.
        refusal: JsonObject = {"kind": "refused", "reason": "denied", "message": "The location is not allowed."}
        phone_side = asyncio.ensure_future(_phone_answers(client, phone, refusal))
        refused: ToolResult = await _call(runtime, gate, "phone_location", {})
        assert refused.is_error and not refused.untrusted and "Dot Next › Location" in refused.text
        assert (await phone_side)["kind"] == "location"

        # An answer of another kind is refused, and ends the run's wait at once with Dot's own words.
        polling = asyncio.ensure_future(client.get("/phone/asks/next", headers=phone))
        asking = asyncio.ensure_future(_call(runtime, gate, "phone_location", {}))
        location_ask = (await polling).json()
        wrong: httpx.Response = await client.post(
            f"/phone/asks/{location_ask['id']}",
            json={"answer": {"kind": "events", "events": [], "more": False}},
            headers=phone,
        )
        assert wrong.status_code == 422, wrong.text
        with pytest.raises(PhoneAnswerUnreadable, match="another kind"):
            await asking


async def test_the_phone_finds_a_contact_and_only_the_fields_asked_reach_the_run(own_home: Path) -> None:
    """Item 2621: a contacts search goes to the phone with its fields; a field the phone sent beside them is not
    written; the answer is fenced and taints the run; a contacts list the owner has not connected yet is said so."""
    async with served(own_home) as (client, _, runtime):
        _, phone = await pair_phone(client)
        gate = _Gate()
        found: JsonObject = {
            "kind": "contacts",
            "contacts": [
                {
                    "id": "C-1",
                    "name": "Ada Lovelace",
                    "organization": "Analytical Engines",
                    "job_title": "Engineer",
                    "phones": [{"label": "mobile", "value": "+44 20 7946 0000"}],
                    "emails": [{"label": "work", "value": "ada@example.com"}],
                    "addresses": [],
                }
            ],
            "more": False,
        }
        phone_side = asyncio.ensure_future(_phone_answers(client, phone, found))
        await _open(runtime, phone_side)
        result: ToolResult = await _call(
            runtime, gate, "phone_contacts_search", {"query": " Ada ", "fields": ["phones"]}
        )
        ask: JsonObject = await phone_side
        assert ask == {"id": ask["id"], "kind": "contacts_search", "query": "Ada", "fields": ["phones"], "limit": 10}
        assert result.untrusted and not result.is_error and "<account_content" in result.text
        assert "+44 20 7946 0000" in result.text and "Ada Lovelace" in result.text
        assert "ada@example.com" not in result.text and "Analytical" not in result.text, "only the fields asked"
        assert (gate.shown[-1].kind, gate.shown[-1].risk, gate.shown[-1].flags) == ("read", "low", ())

        not_yet: JsonObject = {"kind": "refused", "reason": "not_asked", "message": "Contacts are not connected."}
        phone_side = asyncio.ensure_future(_phone_answers(client, phone, not_yet))
        refused: ToolResult = await _call(
            runtime, gate, "phone_contacts_search", {"query": "Ada", "fields": ["emails"]}
        )
        await phone_side
        assert refused.is_error and not refused.untrusted and "Settings › Access" in refused.text


async def test_an_opted_in_list_stream_notices_a_phone_without_long_polling(own_home: Path) -> None:
    async with served(own_home) as (client, _, runtime):
        phone_id, phone = await pair_phone(client)
        _, other = await pair_phone(client)
        chat = await runtime.store.create_thread("A chat", "test")
        for path in ("/threads/stream", f"/threads/{chat.id}/stream"):
            async with client.stream("GET", path, headers={**MAC, "X-Dot-Heartbeat": "30"}) as web:
                assert web.status_code == 200 and "X-Dot-Heartbeat" not in web.headers
        async with client.stream("GET", "/threads/stream", headers=phone) as old:
            assert old.status_code == 200 and "X-Dot-Heartbeat" not in old.headers
        async with client.stream(
            "GET", f"/threads/{chat.id}/stream", headers={**phone, "X-Dot-Heartbeat": "30"}
        ) as opened:
            assert opened.status_code == 200 and opened.headers["X-Dot-Heartbeat"] == "30"
        assert runtime.phone_link.present() is None, "A chat stream does not enroll for asks."
        assert (await client.get("/phone/asks/next?now=1", headers=MAC)).status_code == 403
        assert (await client.get("/phone/asks/next?now=1", headers=phone)).status_code == 204
        assert runtime.phone_link.present() is None

        async with client.stream("GET", "/threads/stream", headers={**phone, "X-Dot-Heartbeat": "30"}) as live:
            assert live.status_code == 200 and live.headers["X-Dot-Heartbeat"] == "30"
            async with asyncio.timeout(5.0):
                while runtime.phone_link.present() != phone_id:
                    assert not live.is_closed
                    await asyncio.sleep(0.01)
            asking = asyncio.create_task(_call(runtime, _Gate(), "phone_location", {}))
            try:
                async with asyncio.timeout(5.0):
                    async for line in live.aiter_lines():
                        if line == "event: phone_ask_ready":
                            break
                    else:
                        pytest.fail("The list stream ended before the notice.")
                assert (await client.get("/phone/asks/next?now=1", headers=other)).status_code == 204
                next_ask = await client.get("/phone/asks/next?now=1", headers=phone)
                assert next_ask.status_code == 200 and next_ask.json()["kind"] == "location"
                ask_id = next_ask.json()["id"]
                assert (
                    await client.post(
                        f"/phone/asks/{ask_id}",
                        json={"answer": {"kind": "refused", "reason": "denied", "message": "Not allowed."}},
                        headers=phone,
                    )
                ).status_code == 204
                assert (await asking).is_error
                assert (await client.get("/phone/asks/next?now=1", headers=phone)).status_code == 204
            finally:
                asking.cancel()
                await asyncio.gather(asking, return_exceptions=True)
