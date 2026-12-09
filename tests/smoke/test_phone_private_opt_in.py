"""``POST /api/phone/apns`` and a phone's private previews (items 2984 and 3024), on a served daemon: a phone that sent
its preview key has opted in, and the daemon keeps that fact (never the key) until the phone says otherwise or is
removed, so a restart cannot show its lock screen more than it asked. No network and no model service is used."""

import base64
from pathlib import Path

import pytest
from phone_stand_ins import MAC, own_home_of, pair_phone, served

from dotagent.notify.private_preview import KEY_HEADER, opted_in

pytestmark = pytest.mark.asyncio

_TOKENS: dict[str, object] = {"device_token": "ab" * 32, "start_token": None, "environment": "sandbox"}
_KEY: str = base64.b64encode(bytes(range(32))).decode()


@pytest.fixture
def own_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    return own_home_of(tmp_path, monkeypatch)


async def test_the_opt_in_is_kept_until_the_phone_registers_without_a_key_or_is_removed(own_home: Path) -> None:
    async with served(own_home) as (client, _, runtime):
        phone_id, phone = await pair_phone(client)
        other_id, other = await pair_phone(client)
        assert (await client.post("/phone/apns", json=_TOKENS, headers={**phone, KEY_HEADER: _KEY})).status_code == 204
        assert await opted_in(runtime.store, phone_id)
        assert not await opted_in(runtime.store, other_id)
        # A key that cannot be used still says the phone asked for privacy: it is not read as an opt-out.
        assert (await client.post("/phone/apns", json=_TOKENS, headers={**phone, KEY_HEADER: "x"})).status_code == 204
        assert await opted_in(runtime.store, phone_id)
        assert (await client.post("/phone/apns", json=_TOKENS, headers=phone)).status_code == 204
        assert not await opted_in(runtime.store, phone_id)

        assert (await client.post("/phone/apns", json=_TOKENS, headers={**other, KEY_HEADER: _KEY})).status_code == 204
        assert await opted_in(runtime.store, other_id)
        assert (await client.delete(f"/phone/phones/{other_id}", headers=MAC)).status_code == 204
        assert not await opted_in(runtime.store, other_id)


async def test_the_opt_in_is_kept_before_the_device_is(own_home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """An event handled between the two writes would send detailed text to a phone opting in for the first time
    (item 3026): the opt-in is already there when the device row is written."""
    async with served(own_home) as (client, _, runtime):
        phone_id, phone = await pair_phone(client)
        store = runtime.store
        keep_device = store.set_apns_device
        seen: list[bool] = []

        async def watched(*args: object) -> None:
            seen.append(await opted_in(store, phone_id))
            await keep_device(*args)

        monkeypatch.setattr(store, "set_apns_device", watched)
        assert (await client.post("/phone/apns", json=_TOKENS, headers={**phone, KEY_HEADER: _KEY})).status_code == 204
        assert seen == [True]
