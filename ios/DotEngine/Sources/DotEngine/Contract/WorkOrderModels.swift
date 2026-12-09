import Foundation

// A work order as `GET /api/work-orders` lists it (item 907), the fields the phone reads: an order that waits for
// the owner (`escalated`) is answered or dropped from the Agents page (item 3047).

/// One work order (`WorkOrderRecord`), as much of it as the phone shows.
public struct WorkOrder: Codable, Sendable, Hashable, Identifiable {
    public let id: String
    public let title: String
    public let status: String
    public let note: String
}

/// A work order with its agent's name (`WorkOrderView`).
public struct WorkOrderView: Codable, Sendable, Hashable, Identifiable {
    public let order: WorkOrder
    public let agentName: String

    public var id: String { order.id }

    enum CodingKeys: String, CodingKey {
        case order
        case agentName = "agent_name"
    }
}

/// The owner's answer to an escalated work order (`WorkOrderAnswer`, item 3047).
public struct WorkOrderAnswer: Codable, Sendable, Hashable {
    public let answer: String
    public let drop: Bool

    public init(answer: String, drop: Bool) {
        self.answer = answer
        self.drop = drop
    }
}
