import Foundation

/// The words a bot's profile uses for the existing Mac connection and chat states.
public enum BotProfileStatus: String, Sendable {
    case offline, waiting, working, connected

    public init(connected: Bool, state: RowState) {
        guard connected else { self = .offline; return }
        switch state {
        case .needsYou: self = .waiting
        case .working, .waitingOnHelpers: self = .working
        case .waiting, .rest: self = .connected
        }
    }
}

/// A read-only view of the skills and connected services that offer an action this bot can use.
public struct BotProfileCapabilities: Equatable, Sendable {
    public let apps: [String]
    public let skills: [String]

    public init(allowed: [String], palette: PaletteView) {
        let tools: Set<String> = Set(allowed)
        func permits(_ name: String) -> Bool { tools.isEmpty || tools.contains(name) }
        var apps: [String] = (palette.servers ?? []).filter { $0.tools.contains { permits($0.name) } }.map {
            $0.name.replacingOccurrences(of: "-", with: " ").replacingOccurrences(of: "_", with: " ").capitalized
        }
        if ["mail_search", "mail_read", "calendar_events"].contains(where: permits) {
            apps += palette.accounts.map(\.providerName)
        }
        var seen: Set<String> = []
        self.apps = apps.filter { seen.insert($0).inserted }
        self.skills = permits("skill") ? palette.skills.map(\.name) : []
    }
}
