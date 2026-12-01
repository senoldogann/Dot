"""The owner's Face ID on a paired phone, stood in for by a key of the test's own (item 2339): a broker that takes it
judges a payment's yes as the daemon does, with a real signature over the card's own message."""

import base64
from functools import partial
from pathlib import Path

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from dotagent.agent.approvals import ApprovalBroker
from dotagent.payments.keys import PaymentKeys, payment_proven
from dotagent.payments.proof import PaymentProof, payment_message

OWNERS_PHONE: str = "phone_owner"


class OwnersFace:
    """A Face ID key registered for :data:`OWNERS_PHONE` in a keys file of ``folder``."""

    def __init__(self, folder: Path) -> None:
        self._key: ec.EllipticCurvePrivateKey = ec.generate_private_key(ec.SECP256R1())
        point: bytes = self._key.public_key().public_bytes(
            serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
        )
        self.keys: PaymentKeys = PaymentKeys(folder / "payment_keys.json")
        self.keys.set_phone(OWNERS_PHONE, base64.b64encode(point).decode())

    def wire(self, broker: ApprovalBroker) -> None:
        """Have ``broker`` judge payments by this key, as the runtime has it judge them by the owner's."""
        broker.prove_payments_with(partial(payment_proven, self.keys))

    def proof(self, approval_id: str) -> PaymentProof:
        """The owner's yes to the payment card ``approval_id``, after Face ID."""
        signature: bytes = self._key.sign(payment_message(approval_id), ec.ECDSA(hashes.SHA256()))
        return PaymentProof(
            kind="phone",
            key_id=OWNERS_PHONE,
            signature=base64.b64encode(signature).decode(),
            client_data="",
            authenticator_data="",
        )
