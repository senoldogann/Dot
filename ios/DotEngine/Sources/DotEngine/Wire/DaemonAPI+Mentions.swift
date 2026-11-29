import Foundation

// The routes of Your posts (item 2144), as the web's `mentionscard.js` calls them. A handle changed from a phone is
// refused (403 with `context.phone`): it is set on the Mac.

extension DaemonAPI {
    public func mentions() async throws(DaemonRequestError) -> MentionsView { try await get("/api/mentions", query: []) }

    public func setMentions(_ settings: MentionSettings) async throws(DaemonRequestError) -> MentionsView {
        try await send("PUT", "/api/mentions", body: Self.json(settings))
    }

    /// A look at once at each platform with a handle; 409 while switched off or under the emergency stop.
    public func checkMentions() async throws(DaemonRequestError) -> MentionsCheck { try await send("POST", "/api/mentions/check", body: nil) }
}
