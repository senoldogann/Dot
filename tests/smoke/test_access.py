"""Access (items 2622 and 2623) on a served daemon: Dot Next tells what iOS lets it reach with its own key, the Mac's
token cannot, and ``GET /api/access`` says where every row stands, never cached and with no id of a phone. No network
and no model service is used."""

import json
from pathlib import Path

import httpx
import pytest
from phone_stand_ins import MAC, own_home_of, pair_phone, served

from dotagent.core.paths import phone_access_path
from dotagent.core.types import JsonObject
from dotagent.phone.access import KeptReports

pytestmark = pytest.mark.asyncio

_TOLD: JsonObject = {"calendars": "allowed", "contacts": "limited", "location": "denied"}


@pytest.fixture
def own_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    return own_home_of(tmp_path, monkeypatch)


def _states(view: JsonObject) -> dict[str, str]:
    rows = view["rows"]
    assert isinstance(rows, list)
    return {str(row["id"]): str(row["state"]) for row in rows if isinstance(row, dict)}


async def test_the_phone_tells_its_permissions_and_access_shows_them(own_home: Path) -> None:
    async with served(own_home) as (client, _, _runtime):
        before: httpx.Response = await client.get("/access", headers=MAC)
        assert before.status_code == 200, before.text
        assert before.headers["cache-control"] == "no-store"
        assert _states(before.json())["contacts"] == "no_phone"

        phone_id, phone = await pair_phone(client)
        assert _states((await client.get("/access", headers=MAC)).json())["calendar"] == "unknown"

        refused: httpx.Response = await client.put("/phone/access", json=_TOLD, headers=MAC)
        assert refused.status_code == 403, "a report is one phone's: the Mac's token cannot tell it"
        wrong: httpx.Response = await client.put(
            "/phone/access", json={**_TOLD, "contacts": "write_only"}, headers=phone
        )
        assert wrong.status_code == 422, "each permission has its own states"
        told: httpx.Response = await client.put("/phone/access", json=_TOLD, headers=phone)
        assert told.status_code == 204, told.text
        # A Dot Next of before item 2713 also tells the Reminders permission: taken, and not kept.
        older: httpx.Response = await client.put(
            "/phone/access", json={**_TOLD, "reminders": "not_asked"}, headers=phone
        )
        assert older.status_code == 204, older.text

        for headers in (MAC, phone):
            view: JsonObject = (await client.get("/access", headers=headers)).json()
            states: dict[str, str] = _states(view)
            assert (states["calendar"], states["contacts"], states["location"]) == (
                "connected",
                "limited",
                "off_in_settings",
            )
            assert states["devices"] == "added" and phone_id not in json.dumps(view), "no phone's id in the answer"
        kept: KeptReports = KeptReports.model_validate_json(phone_access_path().read_text(encoding="utf-8"))
        assert list(kept.phones) == [phone_id] and kept.phones[phone_id].report.model_dump() == _TOLD

        # A phone removed: its report is no longer shown.
        removed: httpx.Response = await client.delete(f"/phone/phones/{phone_id}", headers=MAC)
        assert removed.status_code == 204, removed.text
        assert _states((await client.get("/access", headers=MAC)).json())["contacts"] == "no_phone"
