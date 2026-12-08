import Foundation

// The saved outputs (item 2870; the daemon's routes of item 2858). Each call is made once; the page that made it shows
// the failure and its Retry.

private struct SaveBody: Encodable {
    let pageId: String
    enum CodingKeys: String, CodingKey { case pageId = "page_id" }
}

private struct PinBody: Encodable { let pinned: Bool }

private struct RestoreBody: Encodable {
    let revision: Int
    let expectedRevision: Int
    enum CodingKeys: String, CodingKey {
        case revision
        case expectedRevision = "expected_revision"
    }
}

extension DaemonAPI {
    /// The saved outputs, the pinned ones first, then the most lately changed; `query` keeps those whose title holds it.
    public func savedOutputs(matching query: String = "") async throws(DaemonRequestError) -> [SavedOutput] {
        try await get("/api/saved", query: query.isEmpty ? [] : [URLQueryItem(name: "q", value: query)])
    }

    /// The saved outputs that have a revision of the shown page `pageId`: not empty when the page is already saved.
    public func savedOutputs(ofPage pageId: String) async throws(DaemonRequestError) -> [SavedOutput] {
        try await get("/api/saved", query: [URLQueryItem(name: "page_id", value: pageId)])
    }

    /// Saves a shown page; one that is already saved answers its output. 404 when the page is gone.
    public func savePage(_ pageId: String) async throws(DaemonRequestError) -> SavedOutput {
        try await send("POST", "/api/saved", body: Self.json(SaveBody(pageId: pageId)))
    }

    /// A saved output and all its revisions, the newest first.
    public func savedDetail(_ id: String) async throws(DaemonRequestError) -> SavedOutputDetail {
        try await get("/api/saved/\(id)", query: [])
    }

    /// Pins a saved output (first among the pinned) or unpins it.
    public func pinSaved(_ id: String, pinned: Bool) async throws(DaemonRequestError) -> SavedOutput {
        try await send("PATCH", "/api/saved/\(id)", body: Self.json(PinBody(pinned: pinned)))
    }

    /// Publishes revision `revision` as the new current one. `expected` is the revision the owner saw as current: another
    /// change since answers 409 and nothing is written.
    public func restoreSaved(_ id: String, revision: Int, expected: Int) async throws(DaemonRequestError) -> SavedOutputDetail {
        try await send("POST", "/api/saved/\(id)/restore", body: Self.json(RestoreBody(revision: revision, expectedRevision: expected)))
    }

    /// Removes a saved output with its revisions; the chat and the page stay.
    public func deleteSaved(_ id: String) async throws(DaemonRequestError) {
        try await sendVoid("DELETE", "/api/saved/\(id)", body: nil)
    }
}
