import Foundation

// The handover of this iPhone to a task (item 2334, `docs/phone-control.md`): `GET /api/phone/lease` says who holds
// the phone and which question waits, `POST /api/phone/lease/{id}` answers it, `DELETE /api/phone/lease` takes the
// phone back and `PUT /api/phone/take` sets how it is handed over. The daemon's models are
// `dotagent.server.routes_phone_lease`.

/// How a task comes to hold the phone (`[phone] take`): asked each time; taken while it charges and nobody uses it,
/// else asked; or only then, never asked.
public enum PhoneTakeRule: String, Codable, Sendable, CaseIterable {
    case ask
    case idleThenAsk = "idle_then_ask"
    case idleOnly = "idle_only"
}

/// The task that holds the phone, the seconds it has left and how it was given ("asked" or "idle").
public struct PhoneHeld: Codable, Sendable, Equatable {
    public let runId: String
    public let leftS: Int
    public let given: String

    enum CodingKeys: String, CodingKey {
        case given
        case runId = "run_id"
        case leftS = "left_s"
    }
}

/// The question that waits for the owner: its id, the task and its chat's title, the minutes asked, and whether the
/// task read outside content.
public struct PhoneAsked: Codable, Sendable, Equatable, Identifiable {
    public let askId: String
    public let runId: String
    public let threadId: String
    public let chat: String
    public let minutes: Int
    public let tainted: Bool

    public var id: String { askId }

    enum CodingKeys: String, CodingKey {
        case chat, minutes, tainted
        case askId = "ask_id"
        case runId = "run_id"
        case threadId = "thread_id"
    }
}

/// The handover as the daemon has it; `take` is `nil` while `[phone]` is off.
public struct PhoneLease: Codable, Sendable, Equatable {
    public let enabled: Bool
    public let take: PhoneTakeRule?
    public let held: PhoneHeld?
    public let asked: PhoneAsked?
}

struct PhoneLeaseAnswer: Encodable {
    let allow: Bool
    /// The phone's Face ID signature over `handoverMessage` for an Allow (item 2342), empty for a Deny.
    let signature: String
}

struct PhoneTakeSetting: Encodable {
    let take: PhoneTakeRule
    let at: Int
    let signature: String
}
