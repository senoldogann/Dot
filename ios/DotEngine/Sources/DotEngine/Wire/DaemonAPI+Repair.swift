import Foundation

/// `GET /api/repair`: the book of problems Dot found going wrong again and again, and when it looks at its record
/// ("05:30", or "off"). The problems come open first, then the most seen.
public struct RepairView: Decodable, Sendable {
    public let time: String
    public let leastSeen: Int
    public let lookedAt: Double?
    public let problems: [RepairProblem]

    private enum CodingKeys: String, CodingKey {
        case time, problems
        case leastSeen = "least_seen"
        case lookedAt = "looked_at"
    }
}

public struct RepairProblem: Decodable, Identifiable, Sendable {
    public let id: String
    public let title: String
    public let evidence: [String]
    public let count: Int
    public let firstAt: Double
    public let lastAt: Double
    public let open: Bool
    public let note: String

    private enum CodingKeys: String, CodingKey {
        case id, title, evidence, count, open, note
        case firstAt = "first_at"
        case lastAt = "last_at"
    }
}

extension DaemonAPI {
    public func repair() async throws(DaemonRequestError) -> RepairView {
        try await get("/api/repair", query: [])
    }

    /// `POST /api/repair/look`: looks at the record now; it only detects, nothing is changed.
    public func repairLook() async throws(DaemonRequestError) -> RepairView {
        try await send("POST", "/api/repair/look", body: nil)
    }
}
