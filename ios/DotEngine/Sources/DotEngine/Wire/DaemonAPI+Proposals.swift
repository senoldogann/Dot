import Foundation

// What Dot proposes, for Activity (PLAN §26: its proposals reach the owner through Activity): a plugin the nightly
// scout found (item 712, `routes_gallery.py`). The owner answers each; the Plugins page is the Mac's.

/// A plugin the scout proposes (`ScoutCandidateView`): new or an update (`kind`), who publishes it and how far that is
/// trusted (`tier`), what it does, why it fits, what its skills need, what the review made of it (`risk`, `nil` before
/// one) and its skills.
public struct PluginProposal: Codable, Sendable, Hashable, Identifiable {
    public let id: String
    public let kind: String
    public let name: String
    public let publisher: String
    public let tier: String
    public let does: String
    public let why: String
    public let needs: String
    public let risk: String?
    public let skills: [String]

    /// One per plugin and kind: an update of a plugin may wait beside nothing else of its name.
    public var key: String { "\(kind):\(id)" }
}

/// `GET /api/plugin-scout`: the proposals waiting for the owner, newest first.
public struct ScoutProposals: Codable, Sendable, Hashable {
    public let proposals: [PluginProposal]
}

extension DaemonAPI {
    /// The scout's proposals waiting for the owner.
    public func pluginProposals() async throws(DaemonRequestError) -> ScoutProposals {
        try await get("/api/plugin-scout", query: [])
    }

    /// Installs the proposed plugin, or takes the proposed update, at the commit the scout checked.
    public func installPluginProposal(_ proposal: PluginProposal) async throws(DaemonRequestError) {
        try await scoutDecision(proposal, "install")
    }

    /// Skips the proposal: the scout does not propose it again.
    public func skipPluginProposal(_ proposal: PluginProposal) async throws(DaemonRequestError) {
        try await scoutDecision(proposal, "skip")
    }

    private func scoutDecision(_ proposal: PluginProposal, _ decision: String) async throws(DaemonRequestError) {
        let path: String = "/api/plugin-scout/\(proposal.id)/\(decision)"
        _ = try await data(request(method: "POST", path: path, query: [URLQueryItem(name: "kind", value: proposal.kind)], body: nil), path: path)
    }
}
