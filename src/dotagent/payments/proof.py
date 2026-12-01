"""Pure checks of the proof a payment's yes carries (item 2339, the owner's yes of 2026-12-01): a payment is answered
by the owner's body, not by a key or a tap that a run could give.

Two proofs are taken, each over the payment's own challenge, :func:`payment_challenge` (the SHA-256 of
``dot-payment:<approval id>``), so that one proof answers one card:

- ``phone``: an ECDSA P-256 signature (X9.62, SHA-256 of the challenge's message) by the Secure Enclave key of a paired
  phone, which iOS uses only after Face ID or Touch ID (access control ``biometryCurrentSet``) and never lets out of
  the phone. Its public key was registered with that phone's own key.
- ``passkey``: a WebAuthn assertion (ES256) by a passkey whose registration a paired phone confirmed with that same
  key: its client data is of type ``webauthn.get``, carries the challenge and one of Dot's origins, and its
  authenticator data names Dot's relying party and has user presence and user verification set.

A WebDriverAgent tap, a click in Dot's window, a run with the installation's token or a phone's key gives neither.
"""

import base64
import binascii
import hashlib
import json
from collections.abc import Collection
from typing import Literal

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from pydantic import Field

from dotagent.core.types import FrozenModel

_FLAG_USER_PRESENT: int = 0x01
_FLAG_USER_VERIFIED: int = 0x04
_RP_HASH_BYTES: int = 32
_AUTH_DATA_MIN: int = 37
_MOST_B64: int = 16_384


class PaymentProof(FrozenModel):
    """What a payment's yes carries: ``kind``, the id of what signed (a paired phone's id, or a passkey's credential
    id, base64url) and the signature (base64); a passkey's also its client data and authenticator data (base64url, as
    WebAuthn gives them)."""

    kind: Literal["phone", "passkey"]
    key_id: str = Field(min_length=1, max_length=512)
    signature: str = Field(min_length=1, max_length=_MOST_B64)
    client_data: str = Field(max_length=_MOST_B64)
    authenticator_data: str = Field(max_length=_MOST_B64)


def payment_message(approval_id: str) -> bytes:
    """The message a phone signs for the card ``approval_id``."""
    return f"dot-payment:{approval_id}".encode()


def passkey_message(passkey_id: str) -> bytes:
    """The message a phone signs to confirm the passkey ``passkey_id``."""
    return f"dot-passkey:{passkey_id}".encode()


def payment_challenge(approval_id: str) -> bytes:
    """The WebAuthn challenge of the card ``approval_id``: the SHA-256 of its message."""
    return hashlib.sha256(payment_message(approval_id)).digest()


def _b64(text: str) -> bytes | None:
    """Base64, standard or URL-safe, padded or not; ``None`` for text that is neither."""
    cleaned: str = text.strip().replace("-", "+").replace("_", "/")
    try:
        return base64.b64decode(cleaned + "=" * (-len(cleaned) % 4), validate=True)
    except (binascii.Error, ValueError):
        return None


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def phone_public_key(raw: str) -> ec.EllipticCurvePublicKey | None:
    """A phone's public key as it registers it (base64 of the X9.63 point iOS exports), ``None`` when it is not a P-256
    point."""
    data: bytes | None = _b64(raw)
    if data is None:
        return None
    try:
        return ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), data)
    except ValueError:
        return None


def passkey_public_key(raw: str) -> ec.EllipticCurvePublicKey | None:
    """A passkey's public key as the browser gives it (``getPublicKey()``: base64 of a SubjectPublicKeyInfo), ``None``
    when it is not a P-256 key (ES256, the one algorithm taken)."""
    data: bytes | None = _b64(raw)
    if data is None:
        return None
    try:
        key = serialization.load_der_public_key(data)
    except ValueError:
        return None
    if not isinstance(key, ec.EllipticCurvePublicKey) or not isinstance(key.curve, ec.SECP256R1):
        return None
    return key


def signed_by(key: ec.EllipticCurvePublicKey, message: bytes, signature: str) -> bool:
    """Whether ``signature`` (base64 of a DER ECDSA signature) is ``key``'s over ``message`` with SHA-256."""
    der: bytes | None = _b64(signature)
    if der is None:
        return False
    try:
        key.verify(der, message, ec.ECDSA(hashes.SHA256()))
    except InvalidSignature:
        return False
    return True


def passkey_asserts(
    key: ec.EllipticCurvePublicKey,
    proof: PaymentProof,
    challenge: bytes,
    rp_id: str,
    origins: Collection[str],
) -> bool:
    """Whether ``proof`` is a WebAuthn assertion of ``key`` over ``challenge`` for the relying party ``rp_id`` from one
    of ``origins``, made with the user present and verified."""
    client_data: bytes | None = _b64(proof.client_data)
    auth_data: bytes | None = _b64(proof.authenticator_data)
    if client_data is None or auth_data is None or len(auth_data) < _AUTH_DATA_MIN:
        return False
    try:
        parsed: object = json.loads(client_data)
    except ValueError:
        return False
    if not isinstance(parsed, dict):
        return False
    if parsed.get("type") != "webauthn.get" or parsed.get("challenge") != b64url(challenge):
        return False
    if parsed.get("origin") not in origins:
        return False
    if auth_data[:_RP_HASH_BYTES] != hashlib.sha256(rp_id.encode()).digest():
        return False
    flags: int = auth_data[_RP_HASH_BYTES]
    if not (flags & _FLAG_USER_PRESENT and flags & _FLAG_USER_VERIFIED):
        return False
    return signed_by(key, auth_data + hashlib.sha256(client_data).digest(), proof.signature)
