import Foundation

// The routes of the owner's Share and Discard on a post card (item 2358, `routes_post_shares.py`), the ones the web's
// `postcard.js` calls: a press names the card by its run, its `cards_shown` event and its index there; a queued share is
// cancelled, a failed one tried again. What became of it comes back as `post_draft_settled` on the card's run. A call is
// made once; the card that made it says the failure and offers the tap again.

/// The owner's press on a post card: `share` or `discard`; `handle` is their yes to "Post as @…?".
public struct PostSharePress: Encodable, Sendable, Equatable {
    public let runId: String
    public let eventId: Int
    public let cardIndex: Int
    public let action: String
    public let handle: String?

    public init(runId: String, eventId: Int, cardIndex: Int, action: String, handle: String?) {
        self.runId = runId
        self.eventId = eventId
        self.cardIndex = cardIndex
        self.action = action
        self.handle = handle
    }

    enum CodingKeys: String, CodingKey {
        case runId = "run_id"
        case eventId = "event_id"
        case cardIndex = "card_index"
        case action, handle
    }
}

/// A share as the routes answer it (`PostShareRecord`): the fields the card reads.
public struct PostShareRecord: Decodable, Sendable, Equatable {
    public let id: String
    /// `queued`, `sharing`, `shared`, `failed`, `unknown` or `discarded`.
    public let state: String
    public let dueAt: Double
    public let url: String?
    public let error: String?
    public let handle: String

    enum CodingKeys: String, CodingKey {
        case id, state, url, error, handle
        case dueAt = "due_at"
    }

    /// The card's share the answer says, as the event that follows it will (`posts/shares.py` `_STATUS_OF`); a share
    /// posted is left to that event, which carries its words.
    public var share: ShownPosts.Share? {
        let status: ShownPosts.ShareStatus? =
            switch state {
            case "queued": .queued
            case "sharing": .sharing
            case "failed": .failed
            case "unknown": .unknown
            case "discarded": .cancelled
            default: nil
            }
        guard let status else { return nil }
        return ShownPosts.Share(
            status: status, shareId: id, url: nil, error: error, dueAt: status == .queued ? dueAt : nil, text: nil, handle: handle)
    }
}

/// The daemon's question on a Share where no account of the owner's is set for the platform (422 `needs_handle`):
/// `suggested` is the card's own handle, empty when it names none.
public struct HandleAsk: Sendable, Equatable {
    public let suggested: String
}

private struct HandleAskBody: Decodable {
    let context: HandleAskContext?
}

private struct HandleAskContext: Decodable {
    let needsHandle: Bool?
    let suggested: String?

    enum CodingKeys: String, CodingKey {
        case needsHandle = "needs_handle"
        case suggested
    }
}

extension DaemonRequestError {
    /// The question "Post as @…?" when this is the 422 of a Share that names no account of the owner's; `nil` otherwise.
    public var handleAsk: HandleAsk? {
        guard case .status(_, 422, let body) = self, let data: Data = body.data(using: .utf8),
            let answer: HandleAskBody = try? JSONDecoder().decode(HandleAskBody.self, from: data), answer.context?.needsHandle == true
        else { return nil }
        return HandleAsk(suggested: String((answer.context?.suggested ?? "").trimmingPrefix("@")))
    }
}

extension DaemonAPI {
    /// Share or Discard a post card (`POST /api/post-shares`): 409 when it was pressed already, 422 when it cannot be
    /// shared (`handleAsk` when no account of the owner's is set for its platform).
    public func pressPostShare(_ press: PostSharePress) async throws(DaemonRequestError) -> PostShareRecord {
        try await send("POST", "/api/post-shares", body: Self.json(press))
    }

    /// Takes a queued share back to the card's draft; 409 when its run started already.
    public func cancelPostShare(_ id: String) async throws(DaemonRequestError) -> PostShareRecord {
        try await send("POST", "/api/post-shares/\(id)/cancel", body: nil)
    }

    /// Tries a failed share again, queued for its time; 409 for a share that did not fail.
    public func retryPostShare(_ id: String) async throws(DaemonRequestError) -> PostShareRecord {
        try await send("POST", "/api/post-shares/\(id)/retry", body: nil)
    }
}
