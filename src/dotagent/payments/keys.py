"""The public keys that prove a payment's yes (item 2339), kept in ``payment_keys.json`` of Dot's home, which the
agent neither reads nor writes (``runtime._guarded_files``): each paired phone's Face ID key, registered with that
phone's own key, and the passkeys of the web UI, each usable once a paired phone confirmed it after Face ID. A run
with the installation's token can register a passkey, but not confirm it: no key it holds answers a payment.

:class:`PaymentKeys` is the adapter over the file (blocking: call it off the event loop); :class:`PaymentVerifier`
judges a proof against it.
"""

import asyncio
import os
import secrets
import time
from pathlib import Path

from pydantic import Field

from dotagent.core.errors import InvalidValueError, NotFoundError
from dotagent.core.logs import get_logger
from dotagent.core.types import FrozenModel
from dotagent.payments.proof import (
    PaymentProof,
    passkey_asserts,
    passkey_message,
    passkey_public_key,
    payment_challenge,
    payment_message,
    phone_public_key,
    signed_by,
)
from dotagent.store.models import ApprovalRecord

log = get_logger(__name__)

_ID_BYTES: int = 9


class Passkey(FrozenModel):
    """A passkey of the web UI: ``id`` Dot's own, ``credential_id`` WebAuthn's (base64url), its public key (base64 of a
    SubjectPublicKeyInfo), the relying party and the origin it was made for, its label, when it was made, and the phone
    that confirmed it (``None`` until one did: it answers nothing until then)."""

    id: str
    credential_id: str = Field(min_length=1, max_length=1024)
    public_key: str = Field(min_length=1, max_length=4096)
    rp_id: str
    origin: str
    label: str
    created_at: float
    confirmed_by: str | None


class KeysFile(FrozenModel):
    """The file's content: each paired phone's Face ID key (base64 of its X9.63 point), by the phone's id, and the
    passkeys."""

    phones: dict[str, str]
    passkeys: list[Passkey]


# A hand-off's yes says the owner did the step themselves: Dot pays nothing on it.
_HANDOFF: str = "handoff"


def is_payment(record: ApprovalRecord) -> bool:
    """Whether a yes to the card ``record`` lets Dot pay: its step carries the policy's ``financial`` flag and the card
    is no hand-off (whose yes says the owner did it themselves, so Dot pays nothing)."""
    flags: object = record.args.get("flags")
    return isinstance(flags, list) and "financial" in flags and record.severity != _HANDOFF


class PaymentKeys:
    """The keys file at ``path``."""

    def __init__(self, path: Path) -> None:
        self._path: Path = path

    def read(self) -> KeysFile:
        if not self._path.exists():
            return KeysFile(phones={}, passkeys=[])
        return KeysFile.model_validate_json(self._path.read_text(encoding="utf-8"))

    def _write(self, content: KeysFile) -> None:
        temporary: Path = self._path.with_name(f".{self._path.name}.{secrets.token_hex(4)}")
        temporary.write_text(content.model_dump_json(indent=2), encoding="utf-8")
        os.chmod(temporary, 0o600)
        os.replace(temporary, self._path)

    def set_phone(self, phone_id: str, public_key: str) -> None:
        """Keep ``public_key`` as the Face ID key of the paired phone ``phone_id`` (it replaces one it had)."""
        if phone_public_key(public_key) is None:
            raise InvalidValueError("the phone's key is not a P-256 public key", {"phone": phone_id})
        content: KeysFile = self.read()
        self._write(content.model_copy(update={"phones": {**content.phones, phone_id: public_key}}))
        log.info("payment_phone_key_set", phone=phone_id)

    def forget_phone(self, phone_id: str) -> None:
        """A removed phone's key goes, and so does every passkey it confirmed."""
        content: KeysFile = self.read()
        phones: dict[str, str] = {key: value for key, value in content.phones.items() if key != phone_id}
        kept: list[Passkey] = [passkey for passkey in content.passkeys if passkey.confirmed_by != phone_id]
        self._write(KeysFile(phones=phones, passkeys=kept))

    def add_passkey(self, credential_id: str, public_key: str, rp_id: str, origin: str, label: str) -> Passkey:
        """A passkey the web UI made, waiting for a paired phone's confirmation."""
        if passkey_public_key(public_key) is None:
            raise InvalidValueError("the passkey's key is not an ES256 (P-256) public key", {"label": label})
        passkey: Passkey = Passkey(
            id=f"pk_{secrets.token_urlsafe(_ID_BYTES)}",
            credential_id=credential_id,
            public_key=public_key,
            rp_id=rp_id,
            origin=origin,
            label=label,
            created_at=time.time(),
            confirmed_by=None,
        )
        content: KeysFile = self.read()
        self._write(content.model_copy(update={"passkeys": [*content.passkeys, passkey]}))
        log.info("payment_passkey_added", passkey=passkey.id, rp_id=rp_id)
        return passkey

    def confirm_passkey(self, passkey_id: str, phone_id: str, signature: str) -> Passkey:
        """Confirm the passkey ``passkey_id`` by the signature of the paired phone ``phone_id``'s Face ID key over
        :func:`passkey_message`; :class:`InvalidValueError` when it does not hold."""
        content: KeysFile = self.read()
        found: Passkey | None = next((key for key in content.passkeys if key.id == passkey_id), None)
        if found is None:
            raise NotFoundError("no such passkey", {"passkey": passkey_id})
        raw: str | None = content.phones.get(phone_id)
        key = None if raw is None else phone_public_key(raw)
        if key is None or not signed_by(key, passkey_message(passkey_id), signature):
            raise InvalidValueError("the phone's Face ID signature does not hold", {"passkey": passkey_id})
        confirmed: Passkey = found.model_copy(update={"confirmed_by": phone_id})
        self._write(
            content.model_copy(
                update={"passkeys": [confirmed if key.id == passkey_id else key for key in content.passkeys]}
            )
        )
        log.info("payment_passkey_confirmed", passkey=passkey_id, phone=phone_id)
        return confirmed

    def remove_passkey(self, passkey_id: str) -> None:
        content: KeysFile = self.read()
        self._write(content.model_copy(update={"passkeys": [k for k in content.passkeys if k.id != passkey_id]}))


def proves(content: KeysFile, record: ApprovalRecord, proof: PaymentProof) -> bool:
    """Whether ``proof`` answers the payment card ``record``, by the keys ``content`` holds (pure)."""
    if proof.kind == "phone":
        raw: str | None = content.phones.get(proof.key_id)
        key = None if raw is None else phone_public_key(raw)
        return key is not None and signed_by(key, payment_message(record.id), proof.signature)
    passkey: Passkey | None = next(
        (k for k in content.passkeys if k.credential_id == proof.key_id and k.confirmed_by is not None), None
    )
    if passkey is None:
        return False
    found = passkey_public_key(passkey.public_key)
    return found is not None and passkey_asserts(
        found, proof, payment_challenge(record.id), passkey.rp_id, (passkey.origin,)
    )


async def payment_proven(keys: PaymentKeys, record: ApprovalRecord, proof: PaymentProof) -> bool:
    """Whether ``proof`` answers the payment card ``record``, by the keys the owner registered (the file is read off
    the event loop)."""
    content: KeysFile = await asyncio.to_thread(keys.read)
    return proves(content, record, proof)
