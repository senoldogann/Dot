import Foundation

// The last global settings the phone gained (items 2211-2214): the owner's own lines of what Dot knows about them, the
// skills of the Mac's other agents, when the night's self-improvement runs, Snapshots, and the read-only Speed and Open
// source licences pages, as the web's `memory.js`, `skills.js`, `harness.js`, `snapshots.js`, `speed.js` and
// `licences.js` read them.

/// `GET/PUT /api/memories/owner` (item 2211): Dot's lines about the owner, which the night rewrites, and the owner's own
/// corrections, kept as written (at most 20, each up to 300 characters); `updatedAt` 0 before anything was written.
public struct OwnerSection: Codable, Sendable, Hashable {
    public let dotLines: [String]
    public let ownerLines: [String]
    public let updatedAt: Double

    public static let mostLines: Int = 20
    public static let mostCharacters: Int = 300

    enum CodingKeys: String, CodingKey {
        case dotLines = "dot_lines"
        case ownerLines = "owner_lines"
        case updatedAt = "updated_at"
    }

    public init(dotLines: [String], ownerLines: [String], updatedAt: Double) {
        self.dotLines = dotLines
        self.ownerLines = ownerLines
        self.updatedAt = updatedAt
    }
}

/// `GET /api/skills/elsewhere` (item 2212): the skills and the connected apps (MCP servers) of the Mac's other agents.
/// A skill is added from the phone; a server is added on the Mac alone (Dot starts it with its command outside the
/// sandbox, item 678), so the phone lists servers and takes back one added.
public struct FoundElsewhere: Codable, Sendable, Hashable {
    public let skills: [FoundSkill]
    public let servers: [FoundServer]

    public init(skills: [FoundSkill], servers: [FoundServer]) {
        self.skills = skills
        self.servers = servers
    }
}

/// A skill of another agent: `used` when Dot reads its folder already, `added` when the owner added it, `refusal` why
/// it cannot be added (the daemon's words).
public struct FoundSkill: Codable, Sendable, Hashable, Identifiable {
    public let agent: String
    public let name: String
    public let description: String
    public let used: Bool
    public let added: Bool
    public let refusal: String?

    public var id: String { "\(agent)/\(name)" }

    public init(agent: String, name: String, description: String, used: Bool, added: Bool, refusal: String?) {
        self.agent = agent
        self.name = name
        self.description = description
        self.used = used
        self.added = added
        self.refusal = refusal
    }
}

/// A connected app (MCP server) of another agent: `reaches` the program it starts or its URL's host.
public struct FoundServer: Codable, Sendable, Hashable, Identifiable {
    public let agent: String
    public let name: String
    public let reaches: String
    public let used: Bool
    public let added: Bool
    public let refusal: String?

    public var id: String { "\(agent)/\(name)" }

    public init(agent: String, name: String, reaches: String, used: Bool, added: Bool, refusal: String?) {
        self.agent = agent
        self.name = name
        self.reaches = reaches
        self.used = used
        self.added = added
        self.refusal = refusal
    }
}

/// `PUT /api/skills/elsewhere`'s body: a skill or a server by its agent and name, added or taken back.
struct ElsewhereChange: Encodable {
    let kind: String
    let agent: String
    let name: String
    let added: Bool
}

/// When the night's self-improvement runs (item 2213, `GET /api/harness`'s `step_time`): a time of day ("04:10") or
/// "off", and whether the page set it (`page`) or the settings file (`settings`).
public struct HarnessSchedule: Codable, Sendable, Hashable {
    public let stepTime: String
    public let stepTimeSetOn: String

    enum CodingKeys: String, CodingKey {
        case stepTime = "step_time"
        case stepTimeSetOn = "step_time_set_on"
    }

    public init(stepTime: String, stepTimeSetOn: String) {
        self.stepTime = stepTime
        self.stepTimeSetOn = stepTimeSetOn
    }
}

/// The times the night's self-improvement may run at, every half hour, with `current` among them when it is another
/// minute (a time the Mac's page or settings file set); "off" is offered apart.
public func nightTimes(current: String) -> [String] {
    let halves: [String] = (0..<48).map { String(format: "%02d:%02d", $0 / 2, $0 % 2 * 30) }
    guard current != "off", !halves.contains(current) else { return halves }
    return (halves + [current]).sorted()
}

/// `GET /api/snapshots` (item 2213): Snapshots on the Mac, a double tap of ⌘ (or its shortcut) capturing the window in
/// front for the composer; whether the ⌘ key is watched now and, when not, why (the daemon's words).
public struct SnapshotsView: Codable, Sendable, Hashable {
    public let enabled: Bool
    public let appText: Bool
    public let sound: String
    public let animations: Bool
    public let flash: Bool
    public let openDot: Bool
    public let doubleTap: Bool
    public let shortcut: String
    public let listening: Bool
    public let problem: String?

    public static let sounds: [String] = ["click", "pop", "glass", "off"]

    enum CodingKeys: String, CodingKey {
        case enabled, sound, animations, flash, shortcut, listening, problem
        case appText = "app_text"
        case openDot = "open_dot"
        case doubleTap = "double_tap"
    }

    public init(
        enabled: Bool, appText: Bool, sound: String, animations: Bool, flash: Bool, openDot: Bool, doubleTap: Bool, shortcut: String, listening: Bool,
        problem: String?
    ) {
        self.enabled = enabled
        self.appText = appText
        self.sound = sound
        self.animations = animations
        self.flash = flash
        self.openDot = openDot
        self.doubleTap = doubleTap
        self.shortcut = shortcut
        self.listening = listening
        self.problem = problem
    }
}

/// One switch of Snapshots, by the key the daemon takes.
public enum SnapshotSwitch: String, Sendable, CaseIterable {
    case enabled
    case appText = "app_text"
    case doubleTap = "double_tap"
    case openDot = "open_dot"
    case flash
    case animations
}

/// `GET /api/diagnostics/speed` (item 2214): how long each stage of Dot's work took in the window (`24h` or `7d`).
public struct SpeedTable: Codable, Sendable, Hashable {
    public let window: String
    public let runs: Int
    public let rows: [SpeedRow]

    public init(window: String, runs: Int, rows: [SpeedRow]) {
        self.window = window
        self.runs = runs
        self.rows = rows
    }
}

/// A stage and what in it (a model and purpose, a tool, a read), with its count, its median and 95th percentile in
/// seconds and how many took over three seconds.
public struct SpeedRow: Codable, Sendable, Hashable, Identifiable {
    public let stage: String
    public let name: String
    public let n: Int
    public let p50: Double
    public let p95: Double
    public let max: Double
    public let over3s: Int

    public var id: String { "\(stage)/\(name)" }

    enum CodingKeys: String, CodingKey {
        case stage, name, n, p50, p95, max
        case over3s = "over_3s"
    }

    public init(stage: String, name: String, n: Int, p50: Double, p95: Double, max: Double, over3s: Int) {
        self.stage = stage
        self.name = name
        self.n = n
        self.p50 = p50
        self.p95 = p95
        self.max = max
        self.over3s = over3s
    }
}

/// `GET /api/diagnostics/daily` (item 2305): the days asked for, oldest first and today last, and their rows of the
/// daemon's daily numbers (item 2304), today's as its events say so far.
public struct DailyView: Codable, Sendable, Hashable {
    public let days: [String]
    public let today: String
    public let rows: [DailyRow]

    public init(days: [String], today: String, rows: [DailyRow]) {
        self.days = days
        self.today = today
        self.rows = rows
    }
}

/// One number of one day: its name, what it is for (a model, a source, an ending; empty for the whole day), its value
/// and how many samples it was made of.
public struct DailyRow: Codable, Sendable, Hashable {
    public let day: String
    public let name: String
    public let dim: String
    public let value: Double
    public let n: Int

    public init(day: String, name: String, dim: String, value: Double, n: Int) {
        self.day = day
        self.name = name
        self.dim = dim
        self.value = value
        self.n = n
    }
}

/// `GET /api/licences` (item 2214): the Python packages beside the daemon and the tools Dot uses, each with its
/// licence and page.
public struct LicencesView: Codable, Sendable, Hashable {
    public let packages: [PackageLicence]
    public let tools: [ToolLicence]

    public init(packages: [PackageLicence], tools: [ToolLicence]) {
        self.packages = packages
        self.tools = tools
    }
}

public struct PackageLicence: Codable, Sendable, Hashable, Identifiable {
    public let name: String
    public let version: String
    public let licence: String
    public let url: String

    public var id: String { name }

    public init(name: String, version: String, licence: String, url: String) {
        self.name = name
        self.version = version
        self.licence = licence
        self.url = url
    }
}

public struct ToolLicence: Codable, Sendable, Hashable, Identifiable {
    public let name: String
    public let does: String
    public let licence: String
    public let url: String

    public var id: String { name }

    public init(name: String, does: String, licence: String, url: String) {
        self.name = name
        self.does = does
        self.licence = licence
        self.url = url
    }
}
