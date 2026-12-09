import Foundation

public struct InstalledPlugins: Decodable, Sendable {
    public let plugins: [GalleryPlugin]
    public let others: [OtherPlugin]
}

public struct GalleryPlugin: Decodable, Identifiable, Sendable {
    public let id: String
    public let name: String
    public let does: String
    public let state: State
    public let revertible: Bool

    public enum State: String, Decodable, Sendable {
        case available, installed, outdated, updated, taken
    }

    public var installed: Bool {
        switch state {
        case .installed, .outdated, .updated: true
        case .available, .taken: false
        }
    }
}

public struct OtherPlugin: Decodable, Identifiable, Sendable {
    public let name: String
    public let description: String?
    public let servers: Int
    public let own: Bool

    public var id: String { name }
}

extension DaemonAPI {
    public func installedPlugins() async throws(DaemonRequestError) -> InstalledPlugins {
        try await get("/api/plugin-gallery", query: [])
    }

    public func revertInstalledPlugin(_ id: String) async throws(DaemonRequestError) -> InstalledPlugins {
        try await send("POST", "/api/plugin-gallery/\(id)/revert", body: nil)
    }

    public func removeInstalledPlugin(_ id: String) async throws(DaemonRequestError) {
        try await sendVoid("DELETE", "/api/installed-plugins/\(id)", body: nil)
    }
}
