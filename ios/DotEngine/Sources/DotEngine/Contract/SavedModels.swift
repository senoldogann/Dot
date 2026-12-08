import Foundation

/// A page the owner saved (item 2870; the daemon's `GET /api/saved`, item 2858): it has an identity of its own, its
/// title and the chat it came from, and one revision after another. `revision` is the current one, whose page is
/// `pageId`; `pinnedAt` is set while it is pinned.
public struct SavedOutput: Codable, Sendable, Hashable, Identifiable {
    public let id: String
    public let threadId: String
    public let title: String
    public let kind: String
    public let pinnedAt: Double?
    public let createdAt: Double
    public let updatedAt: Double
    public let revision: Int
    public let pageId: String

    public init(
        id: String, threadId: String, title: String, kind: String = "page", pinnedAt: Double?, createdAt: Double,
        updatedAt: Double, revision: Int, pageId: String
    ) {
        self.id = id
        self.threadId = threadId
        self.title = title
        self.kind = kind
        self.pinnedAt = pinnedAt
        self.createdAt = createdAt
        self.updatedAt = updatedAt
        self.revision = revision
        self.pageId = pageId
    }

    enum CodingKeys: String, CodingKey {
        case id, title, kind, revision
        case threadId = "thread_id"
        case pinnedAt = "pinned_at"
        case createdAt = "created_at"
        case updatedAt = "updated_at"
        case pageId = "page_id"
    }

    public var pinned: Bool { pinnedAt != nil }
}

/// One version of a saved output: the page as it stood then. `pageId` is what the page viewer loads (`/pages/<id>`, as
/// any shown page); `source` says how it came to be: `save`, `update` (Dot showed the page again) or `restore`.
public struct SavedRevision: Codable, Sendable, Hashable, Identifiable {
    public let outputId: String
    public let revision: Int
    public let pageId: String
    public let runId: String?
    public let source: String
    public let createdAt: Double

    public var id: Int { revision }

    public init(outputId: String, revision: Int, pageId: String, runId: String?, source: String, createdAt: Double) {
        self.outputId = outputId
        self.revision = revision
        self.pageId = pageId
        self.runId = runId
        self.source = source
        self.createdAt = createdAt
    }

    enum CodingKeys: String, CodingKey {
        case revision, source
        case outputId = "output_id"
        case pageId = "page_id"
        case runId = "run_id"
        case createdAt = "created_at"
    }
}

/// `GET /api/saved/{id}` and what a restore answers: the output and all its revisions, the newest first.
public struct SavedOutputDetail: Codable, Sendable, Hashable {
    public let output: SavedOutput
    public let revisions: [SavedRevision]

    public init(output: SavedOutput, revisions: [SavedRevision]) {
        self.output = output
        self.revisions = revisions
    }
}
