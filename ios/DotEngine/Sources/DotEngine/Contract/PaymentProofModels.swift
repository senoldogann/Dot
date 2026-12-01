import Foundation

// The owner's own proof of a payment's yes (item 2339, `docs/safety.md`): the daemon takes a payment's yes only with
// a signature of this phone's Secure Enclave key, which iOS uses after Face ID alone, over the card's own message. The
// daemon's models are `dotagent.payments` and `dotagent.server.routes_payments`.

/// The message this phone signs to approve the payment card `approval`.
public func paymentMessage(approval: String) -> Data { Data("dot-payment:\(approval)".utf8) }

/// The message this phone signs to confirm the passkey `passkey`, which then approves payments in the web UI.
public func passkeyMessage(passkey: String) -> Data { Data("dot-passkey:\(passkey)".utf8) }

/// The id of the paired phone a key of the daemon's names (`phone.<id>.<secret>`, `dotagent.server.phones`), `nil` for
/// another key: the id a phone's proof names its Face ID key by.
public func phoneId(ofKey key: String) -> String? {
    let parts: [Substring] = key.split(separator: ".", omittingEmptySubsequences: false)
    guard parts.count == 3, parts[0] == "phone", parts[1].count == 12, parts[1].allSatisfy({ $0.isHexDigit && !$0.isUppercase }) else {
        return nil
    }
    return String(parts[1])
}

/// A proof as the daemon reads it (`PaymentProof`): a phone's signature (base64 of the DER ECDSA signature).
public struct PaymentProofBody: Codable, Sendable, Equatable {
    public let kind: String
    public let keyId: String
    public let signature: String
    public let clientData: String
    public let authenticatorData: String

    public init(phone: String, signature: String) {
        kind = "phone"
        keyId = phone
        self.signature = signature
        clientData = ""
        authenticatorData = ""
    }

    enum CodingKeys: String, CodingKey {
        case kind, signature
        case keyId = "key_id"
        case clientData = "client_data"
        case authenticatorData = "authenticator_data"
    }
}

/// A passkey of the web UI: confirmed by a phone (`confirmedBy`) or waiting for one.
public struct PaymentPasskey: Codable, Sendable, Equatable, Identifiable {
    public let id: String
    public let label: String
    public let origin: String
    public let createdAt: Double
    public let confirmedBy: String?

    enum CodingKeys: String, CodingKey {
        case id, label, origin
        case createdAt = "created_at"
        case confirmedBy = "confirmed_by"
    }
}

/// The phones with a Face ID key and the passkeys.
public struct PaymentKeysView: Codable, Sendable, Equatable {
    public let phones: [String]
    public let passkeys: [PaymentPasskey]
}

struct PhoneKeyBody: Encodable { let public_key: String }
struct ConfirmBody: Encodable { let signature: String }

struct ProvenDecisionBody: Encodable {
    let approve: Bool
    let note: String
    let proof: PaymentProofBody
}

extension Ask {
    /// Whether a yes to this card lets Dot pay (item 2339): an approval whose step is a payment. A hand-off's yes says
    /// the owner paid themselves, so Dot pays nothing on it.
    public var isPayment: Bool { kind == .approval && flags.contains("financial") }
}
