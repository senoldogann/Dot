import Foundation
import XCTest

@testable import DotEngine

final class SkillManagementTests: XCTestCase {
    func testRevertedAndRemovedPluginsUseExistingRoutes() async throws {
        let daemon = FakeDaemon(version: "1")
        let gallery = #"{"plugins":[{"id":"reports","name":"Reports","does":"Writes reports","state":"installed","revertible":false}],"others":[]}"#
        daemon.failNext("POST", path: "/api/plugin-gallery/reports/revert", status: 200, body: gallery)
        daemon.failNext("DELETE", path: "/api/installed-plugins/reports", status: 200, body: #"{"servers":[]}"#)
        let api = daemon.api()

        let installed: InstalledPlugins = try await api.revertInstalledPlugin("reports")
        XCTAssertEqual(installed.plugins.first?.installed, true)
        XCTAssertEqual(installed.plugins.first?.revertible, false)
        try await api.removeInstalledPlugin("reports")
        XCTAssertTrue(daemon.requests.contains { $0.method == "DELETE" && $0.path == "/api/installed-plugins/reports" })
    }
}
