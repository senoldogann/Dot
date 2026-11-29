import Foundation

// The safety switches of the Mac's Settings › Rules and Settings › AI services on the phone (item 2205): the macOS
// sandbox of Dot's commands (`[shell] sandbox`, item 262) and the extra checker (`[judge] provider`, item 255). A phone's
// key may switch either on; switching one off is refused to it (403 with `context.phone`, item 678), so the app offers
// off on the Mac only.

/// `GET/PUT /api/shell/sandbox`: whether the processes of a run outside yolo start in the macOS sandbox.
public struct SandboxView: Codable, Sendable, Hashable {
    public let sandbox: Bool

    public init(sandbox: Bool) { self.sandbox = sandbox }
}

/// `GET/PUT /api/judge`: whether the extra checker answers through TypeSafe (`typesafe`) or answers nothing (`none`),
/// and whether its service's key (`keyName`) is set; switching it on without the key is refused.
public struct JudgeView: Codable, Sendable, Hashable {
    public let provider: String
    public let keyName: String
    public let keySet: Bool

    public var on: Bool { provider != "none" }

    enum CodingKeys: String, CodingKey {
        case provider
        case keyName = "key_name"
        case keySet = "key_set"
    }

    public init(provider: String, keyName: String, keySet: Bool) {
        self.provider = provider
        self.keyName = keyName
        self.keySet = keySet
    }
}

/// `GET/PUT /api/desktop-app` (item 2207): whether Dot.app opens when the owner logs in to the Mac, and the language of
/// its own words (`en` or `tr`).
public struct DesktopAppView: Codable, Sendable, Hashable {
    public let startAtLogin: Bool
    public let language: String

    enum CodingKeys: String, CodingKey {
        case startAtLogin = "start_at_login"
        case language
    }

    public init(startAtLogin: Bool, language: String) {
        self.startAtLogin = startAtLogin
        self.language = language
    }
}

/// The context size of a model's runs (item 250, `ContextChoice` in `server/views.py`; item 2206 on the phone): `tokens`
/// the budget of its next run, `chosen` the size chosen for it (`nil`: the default), `defaultTokens` the budget without
/// a choice, `ceiling` the most it may be given (`nil`: its provider does not say its window), `sizes` the sizes besides
/// the default it may be given, smallest first (none: no choice), `summariseAt` the prompt past which its next run
/// summarises its older part.
public struct ContextChoice: Codable, Sendable, Hashable {
    public let tokens: Int
    public let chosen: Int?
    public let defaultTokens: Int
    public let floor: Int
    public let ceiling: Int?
    public let sizes: [Int]
    public let summariseAt: Int

    enum CodingKeys: String, CodingKey {
        case tokens, chosen, floor, ceiling, sizes
        case defaultTokens = "default"
        case summariseAt = "summarise_at"
    }

    public init(tokens: Int, chosen: Int?, defaultTokens: Int, floor: Int, ceiling: Int?, sizes: [Int], summariseAt: Int) {
        self.tokens = tokens
        self.chosen = chosen
        self.defaultTokens = defaultTokens
        self.floor = floor
        self.ceiling = ceiling
        self.sizes = sizes
        self.summariseAt = summariseAt
    }
}

/// `PUT /api/models/context`'s body: `tokens` is sent as `null` for the default, which the daemon requires as a key.
struct ContextSizeBody: Encodable {
    let model: String
    let tokens: Int?

    enum CodingKeys: String, CodingKey { case model, tokens }

    func encode(to encoder: any Encoder) throws {
        var container: KeyedEncodingContainer<CodingKeys> = encoder.container(keyedBy: CodingKeys.self)
        try container.encode(model, forKey: .model)
        try container.encode(tokens, forKey: .tokens)
    }
}
