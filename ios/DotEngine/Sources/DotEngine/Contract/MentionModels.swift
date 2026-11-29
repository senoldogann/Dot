import Foundation

// Your posts (item 2144): the owner's own posts on X and LinkedIn as tasks, as `GET /api/mentions` answers
// (`proactive/mentions.py`: MentionsView).

/// What the owner sets: the switch, their handles (set on the Mac alone), the trigger and the minutes between looks.
public struct MentionSettings: Codable, Sendable, Equatable {
    public let enabled: Bool
    public let xHandle: String
    public let linkedinHandle: String
    public let trigger: String
    public let minutes: Int

    public init(enabled: Bool, xHandle: String, linkedinHandle: String, trigger: String, minutes: Int) {
        self.enabled = enabled
        self.xHandle = xHandle
        self.linkedinHandle = linkedinHandle
        self.trigger = trigger
        self.minutes = minutes
    }

    enum CodingKeys: String, CodingKey {
        case enabled, trigger, minutes
        case xHandle = "x_handle"
        case linkedinHandle = "linkedin_handle"
    }
}

/// How a platform's looks go: its handle, when it last looked and what that came to, or why it failed.
public struct MentionPlatform: Codable, Sendable, Equatable, Identifiable {
    public let platform: String
    public let handle: String
    public let primed: Bool
    public let lookedAt: Double?
    public let nextLookAt: Double?
    public let error: String?
    public let errorAt: Double?
    public let last: String

    public var id: String { platform }

    enum CodingKeys: String, CodingKey {
        case platform, handle, primed, error, last
        case lookedAt = "looked_at"
        case nextLookAt = "next_look_at"
        case errorAt = "error_at"
    }
}

/// A post taken as a task, with the run it started (`nil` while it waits in the chat's queue).
public struct MentionPicked: Codable, Sendable, Equatable, Identifiable {
    public let platform: String
    public let postId: String
    public let url: String
    public let text: String
    public let at: Double
    public let threadId: String?
    public let runId: String?
    public let error: String?

    public var id: String { "\(platform):\(postId)" }

    enum CodingKeys: String, CodingKey {
        case platform, url, text, at, error
        case postId = "post_id"
        case threadId = "thread_id"
        case runId = "run_id"
    }
}

public struct MentionsView: Codable, Sendable, Equatable {
    public let settings: MentionSettings
    public let platforms: [MentionPlatform]
    public let picked: [MentionPicked]
}

/// What one look of Check now came to.
public struct MentionLook: Codable, Sendable, Equatable {
    public let platform: String
    public let end: String
    public let posts: Int
    public let mentions: Int
    public let posted: Int
    public let error: String?
}

/// `POST /api/mentions/check`: each platform's look and the page after.
public struct MentionsCheck: Codable, Sendable, Equatable {
    public let outcomes: [MentionLook]
    public let view: MentionsView
}
