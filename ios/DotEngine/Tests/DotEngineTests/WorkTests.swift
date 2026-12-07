import XCTest

@testable import DotEngine

/// Pausing and resuming a bot (item 465, on the phone's profile menu).
final class WorkTests: XCTestCase {
    func testPausingAndResumingPostToTheAgentsRoutesAndReadThePausedRecord() async throws {
        let daemon: FakeDaemon = FakeDaemon(version: "1.0")
        let api: DaemonAPI = daemon.api()
        let paused: AgentRecord = try await api.pauseAgent("agt_1")
        XCTAssertNotNil(paused.pausedAt)
        let resumed: AgentRecord = try await api.resumeAgent("agt_1")
        XCTAssertNil(resumed.pausedAt)
        XCTAssertEqual(daemon.requests.filter { $0.method == "POST" }.map(\.path), ["/api/agents/agt_1/pause", "/api/agents/agt_1/resume"])
    }
}
