import Foundation

extension DaemonAPI {
    /// The Mac's processor load, memory and disk (`GET /api/system/stats`, item 2834), for "Mac at a glance" at the
    /// foot of This chat. The daemon keeps a reading for two seconds, so a read as often as the sheet makes it is cheap.
    public func macStats() async throws(DaemonRequestError) -> MacStats { try await get("/api/system/stats", query: []) }
}
