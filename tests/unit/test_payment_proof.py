"""The checks of a payment's proof (item 2339): a phone's Face ID signature and a passkey's WebAuthn assertion, each
over its own card, and nothing else."""

import base64
import hashlib
import json
from pathlib import Path

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from dotagent.payments.keys import KeysFile, Passkey, PaymentKeys, is_payment, proves
from dotagent.payments.proof import PaymentProof, b64url, payment_challenge, payment_message
from dotagent.store.models import ApprovalRecord

ORIGIN: str = "https://dots-mac.tail1234.ts.net"
RP_ID: str = "dots-mac.tail1234.ts.net"


def _card(approval_id: str, flags: list[str], severity: str) -> ApprovalRecord:
    return ApprovalRecord(
        id=approval_id, run_id="run_1", created_at=0.0, decided_at=None, status="pending", tool="browser_click",
        summary="Pay", severity=severity, args={"flags": flags}, decided_by=None, note="", digest=None,
        kept_until=None, permit_until=None, used_at=None, scope_thread_id=None,
    )  # fmt: skip


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


def _phone(key: ec.EllipticCurvePrivateKey) -> str:
    return _b64(
        key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    )


def _phone_proof(key: ec.EllipticCurvePrivateKey, approval_id: str) -> PaymentProof:
    signature: bytes = key.sign(payment_message(approval_id), ec.ECDSA(hashes.SHA256()))
    return PaymentProof(
        kind="phone", key_id="phone_1", signature=_b64(signature), client_data="", authenticator_data=""
    )


def _assertion(key: ec.EllipticCurvePrivateKey, approval_id: str, flags: int, origin: str) -> PaymentProof:
    client: bytes = json.dumps(
        {"type": "webauthn.get", "challenge": b64url(payment_challenge(approval_id)), "origin": origin}
    ).encode()
    auth: bytes = hashlib.sha256(RP_ID.encode()).digest() + bytes([flags]) + (1).to_bytes(4, "big")
    signature: bytes = key.sign(auth + hashlib.sha256(client).digest(), ec.ECDSA(hashes.SHA256()))
    return PaymentProof(
        kind="passkey", key_id="cred_1", signature=_b64(signature), client_data=b64url(client),
        authenticator_data=b64url(auth),
    )  # fmt: skip


def _passkey(key: ec.EllipticCurvePrivateKey, confirmed_by: str | None) -> Passkey:
    spki: bytes = key.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    return Passkey(
        id="pk_1", credential_id="cred_1", public_key=_b64(spki), rp_id=RP_ID, origin=ORIGIN, label="Mac",
        created_at=0.0, confirmed_by=confirmed_by,
    )  # fmt: skip


def test_a_card_is_a_payment_by_its_flag_and_a_hand_off_is_not() -> None:
    assert is_payment(_card("a1", ["financial"], "high"))
    assert not is_payment(_card("a1", ["financial"], "handoff"))
    assert not is_payment(_card("a1", ["message_send"], "medium"))


def test_a_phones_face_id_signature_answers_its_own_card_alone() -> None:
    key = ec.generate_private_key(ec.SECP256R1())
    other = ec.generate_private_key(ec.SECP256R1())
    keys: KeysFile = KeysFile(phones={"phone_1": _phone(key)}, passkeys=[])
    card: ApprovalRecord = _card("apr_1", ["financial"], "high")
    assert proves(keys, card, _phone_proof(key, "apr_1"))
    assert not proves(keys, card, _phone_proof(key, "apr_2")), "a proof of another card"
    assert not proves(keys, card, _phone_proof(other, "apr_1")), "a key that is not the phone's"
    assert not proves(KeysFile(phones={}, passkeys=[]), card, _phone_proof(key, "apr_1")), "no phone registered"
    garbled: PaymentProof = _phone_proof(key, "apr_1").model_copy(update={"signature": "not base64!"})
    assert not proves(keys, card, garbled)


def test_a_passkey_answers_once_a_phone_confirmed_it_and_only_with_the_owner_verified() -> None:
    key = ec.generate_private_key(ec.SECP256R1())
    card: ApprovalRecord = _card("apr_1", ["financial"], "high")
    confirmed: KeysFile = KeysFile(phones={}, passkeys=[_passkey(key, "phone_1")])
    assert proves(confirmed, card, _assertion(key, "apr_1", 0x05, ORIGIN))
    # Waiting for a phone: a run with the Mac's token registered it, and nothing it signs answers.
    assert not proves(KeysFile(phones={}, passkeys=[_passkey(key, None)]), card, _assertion(key, "apr_1", 0x05, ORIGIN))
    assert not proves(confirmed, card, _assertion(key, "apr_1", 0x01, ORIGIN)), "present but not verified"
    assert not proves(confirmed, card, _assertion(key, "apr_2", 0x05, ORIGIN)), "another card's challenge"
    assert not proves(confirmed, card, _assertion(key, "apr_1", 0x05, "https://evil.example")), "another origin"


def test_a_keys_file_from_before_established_never_hands_the_first_key_out_again(tmp_path: Path) -> None:
    """A file item 2339 wrote holds phones and no ``established``: trust was given then, so removing its phone does not
    trust the next key that comes (the security review's second round); a file with nothing in it still does."""
    path: Path = tmp_path / "payment_keys.json"
    owner: str = _phone(ec.generate_private_key(ec.SECP256R1()))
    path.write_text(json.dumps({"phones": {"phone_owner": owner}, "passkeys": [], "pending": []}), encoding="utf-8")
    keys: PaymentKeys = PaymentKeys(path)
    keys.forget_phone("phone_owner")
    assert keys.set_phone("phone_new", _phone(ec.generate_private_key(ec.SECP256R1()))) == "pending"
    fresh: PaymentKeys = PaymentKeys(tmp_path / "fresh.json")
    assert fresh.set_phone("phone_first", _phone(ec.generate_private_key(ec.SECP256R1()))) == "trusted"


def test_a_passkey_no_phone_confirmed_leaves_the_first_phone_trusted_on_first_use(tmp_path: Path) -> None:
    """A passkey added before any phone, unconfirmed, gave no trust: the first phone's key is still trusted on first
    use (the pre-push review of the second round's fix)."""
    keys: PaymentKeys = PaymentKeys(tmp_path / "payment_keys.json")
    unconfirmed: Passkey = _passkey(ec.generate_private_key(ec.SECP256R1()), None)
    keys.add_passkey(unconfirmed.credential_id, unconfirmed.public_key, RP_ID, ORIGIN, "Mac")
    assert keys.set_phone("phone_first", _phone(ec.generate_private_key(ec.SECP256R1()))) == "trusted"
