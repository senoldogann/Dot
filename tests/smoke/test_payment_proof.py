"""A payment's yes needs the owner's own proof (item 2339, the owner's yes of 2026-12-01), on a served daemon: a phone
registers its Face ID key with its own key, a passkey answers once a phone confirmed it, and a yes without a proof
that holds is refused on the decision route, from the Mac's token and a phone's key alike, in free mode too. No network
and no model service is used."""

import base64
import hashlib
import json
from pathlib import Path
from urllib.parse import urlsplit

import httpx
import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from phone_stand_ins import MAC, own_home_of, pair_phone, served

from dotagent.core.errors import PaymentNotProven
from dotagent.evals.runner import SCRIPTED_MODEL
from dotagent.payments.proof import b64url, passkey_message, payment_challenge, payment_message
from dotagent.runtime import Runtime
from dotagent.store.models import ApprovalRecord, RunRecord

pytestmark = pytest.mark.asyncio


@pytest.fixture
def own_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    return own_home_of(tmp_path, monkeypatch)


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


def _sign(key: ec.EllipticCurvePrivateKey, message: bytes) -> str:
    return _b64(key.sign(message, ec.ECDSA(hashes.SHA256())))


async def _payment_card(runtime: Runtime, severity: str, flags: list[str]) -> ApprovalRecord:
    thread = await runtime.store.create_thread("Shop", "ui")
    run: RunRecord = await runtime.store.create_run(
        thread.id, "Buy it.", "task", SCRIPTED_MODEL, None, "ui", "medium", "standard", None, "yolo", False, None,
        None,
    )  # fmt: skip
    return await runtime.store.create_approval(run.id, "browser_click", "Pay 12 EUR", severity, {"flags": flags})


def _yes(proof: dict[str, str] | None) -> dict[str, object]:
    return {"approve": True, "note": "", **({"proof": proof} if proof is not None else {})}


async def test_a_payments_yes_is_refused_without_the_owners_proof_on_every_key_and_in_free_mode(
    own_home: Path,
) -> None:
    async with served(own_home) as (client, _, runtime):
        _, phone = await pair_phone(client)
        face = ec.generate_private_key(ec.SECP256R1())
        point: bytes = face.public_key().public_bytes(
            serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
        )
        # The Mac's token registers no key that answers a payment.
        refused: httpx.Response = await client.post("/phone/payment-key", json={"public_key": _b64(point)}, headers=MAC)
        assert refused.status_code == 403
        registered: httpx.Response = await client.post(
            "/phone/payment-key", json={"public_key": _b64(point)}, headers=phone
        )
        assert registered.status_code == 200, registered.text
        phone_id: str = registered.json()["phones"][0]

        card: ApprovalRecord = await _payment_card(runtime, "high", ["financial"])
        decision: str = f"/approvals/{card.id}/decision"
        runtime.approvals.switch_free(True)
        for headers in (MAC, phone):
            plain: httpx.Response = await client.post(decision, json=_yes(None), headers=headers)
            assert plain.status_code == 403 and "Face ID" in plain.text, plain.text
        wrong: dict[str, str] = {
            "kind": "phone", "key_id": phone_id, "signature": _sign(face, payment_message("apr_other")),
            "client_data": "", "authenticator_data": "",
        }  # fmt: skip
        assert (await client.post(decision, json=_yes(wrong), headers=MAC)).status_code == 403
        assert (await runtime.store.get_approval(card.id)).status == "pending", "a refused yes leaves the card open"
        proof: dict[str, str] = {**wrong, "signature": _sign(face, payment_message(card.id))}
        proven: httpx.Response = await client.post(decision, json=_yes(proof), headers=MAC)
        assert proven.status_code == 200 and proven.json()["status"] == "approved", proven.text

        # The yes kept for the owner of a step that waits (items 483, 484) is held to the same proof.
        kept: ApprovalRecord = await _payment_card(runtime, "high", ["financial"])
        with pytest.raises(PaymentNotProven):
            await runtime.approvals.grant(kept, "ui", "", 1e12, None)
        assert (await runtime.store.get_approval(kept.id)).status == "pending"
        # A no needs no proof; a card that is no payment needs none; a hand-off's yes (the owner paid) needs none.
        other: ApprovalRecord = await _payment_card(runtime, "high", ["financial"])
        no: httpx.Response = await client.post(f"/approvals/{other.id}/decision", json={"approve": False}, headers=MAC)
        assert no.json()["status"] == "denied"
        send: ApprovalRecord = await _payment_card(runtime, "medium", ["message_send"])
        assert (await client.post(f"/approvals/{send.id}/decision", json=_yes(None), headers=MAC)).status_code == 200
        handoff: ApprovalRecord = await _payment_card(runtime, "handoff", ["financial"])
        handed: httpx.Response = await client.post(f"/approvals/{handoff.id}/decision", json=_yes(None), headers=MAC)
        assert handed.status_code == 200, handed.text


async def test_a_passkey_answers_a_payment_only_once_a_phone_confirmed_it_after_face_id(own_home: Path) -> None:
    async with served(own_home) as (client, port, runtime):
        _, phone = await pair_phone(client)
        face = ec.generate_private_key(ec.SECP256R1())
        point: bytes = face.public_key().public_bytes(
            serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
        )
        await client.post("/phone/payment-key", json={"public_key": _b64(point)}, headers=phone)
        origin: str = f"http://127.0.0.1:{port}"
        passkey = ec.generate_private_key(ec.SECP256R1())
        spki: bytes = passkey.public_key().public_bytes(
            serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
        )
        # A passkey made with the Mac's token, as a run that reads it could: it waits for a phone.
        added: httpx.Response = await client.post(
            "/payments/passkeys",
            json={"credential_id": "cred_1", "public_key": _b64(spki), "label": "This Mac"},
            headers={**MAC, "Origin": origin},
        )
        assert added.status_code == 200, added.text
        passkey_id: str = added.json()["id"]
        card: ApprovalRecord = await _payment_card(runtime, "high", ["financial"])
        client_data: bytes = json.dumps(
            {"type": "webauthn.get", "challenge": b64url(payment_challenge(card.id)), "origin": origin}
        ).encode()
        rp: str = urlsplit(origin).hostname or ""
        auth: bytes = hashlib.sha256(rp.encode()).digest() + bytes([0x05]) + (7).to_bytes(4, "big")
        proof: dict[str, str] = {
            "kind": "passkey", "key_id": "cred_1",
            "signature": _sign(passkey, auth + hashlib.sha256(client_data).digest()),
            "client_data": b64url(client_data), "authenticator_data": b64url(auth),
        }  # fmt: skip
        decision: str = f"/approvals/{card.id}/decision"
        assert (await client.post(decision, json=_yes(proof), headers=MAC)).status_code == 403, "not confirmed yet"
        confirm: str = f"/payments/passkeys/{passkey_id}/confirm"
        good: dict[str, str] = {"signature": _sign(face, passkey_message(passkey_id))}
        assert (await client.post(confirm, json=good, headers=MAC)).status_code == 403, "only a phone confirms"
        forged: dict[str, str] = {"signature": _sign(passkey, passkey_message(passkey_id))}
        assert (await client.post(confirm, json=forged, headers=phone)).status_code == 422, "the phone's own key"
        assert (await client.post(confirm, json=good, headers=phone)).status_code == 200
        proven: httpx.Response = await client.post(decision, json=_yes(proof), headers=MAC)
        assert proven.status_code == 200 and proven.json()["status"] == "approved", proven.text
