import Foundation

// Item 2339: this phone's Face ID key, a payment's yes with its proof, and the confirmation of a web passkey.

extension DaemonAPI {
    /// Registers this phone's Face ID key (base64 of its X9.63 point); only this phone's own key may.
    public func setPaymentKey(publicKey: String) async throws(DaemonRequestError) -> PaymentKeysView {
        try await send("POST", "/api/phone/payment-key", body: Self.json(PhoneKeyBody(public_key: publicKey)))
    }

    public func paymentKeys() async throws(DaemonRequestError) -> PaymentKeysView {
        try await get("/api/payments/keys", query: [])
    }

    /// The yes to the payment card `approval`, with this phone's signature after Face ID. Never through the outbox:
    /// the signature answers this card alone, and is sent while the owner looks.
    /// With `allowing`, the choice "Allow Dot to do this payment" of a hand-off's card (item 2965): the daemon takes it
    /// only with the same proof, and has Dot make that one click.
    public func approvePayment(approval: String, proof: PaymentProofBody, allowing: Bool = false) async throws(DaemonRequestError) -> ApprovalRecord {
        try await send(
            "POST", "/api/approvals/\(approval)/decision",
            body: Self.json(ProvenDecisionBody(approve: true, note: "", proof: proof, allowPayment: allowing ? true : nil)))
    }

    /// Approves the waiting Face ID key of the phone `phone` with this phone's Face ID signature over `keyMessage`.
    public func approvePaymentKey(phone: String, signature: String) async throws(DaemonRequestError) -> PaymentKeysView {
        try await send("POST", "/api/payments/phone-keys/\(phone)/approve", body: Self.json(ConfirmBody(signature: signature)))
    }

    /// Confirms the passkey `passkey` with this phone's signature after Face ID.
    public func confirmPasskey(_ passkey: String, signature: String) async throws(DaemonRequestError) -> PaymentPasskey {
        try await send("POST", "/api/payments/passkeys/\(passkey)/confirm", body: Self.json(ConfirmBody(signature: signature)))
    }
}
