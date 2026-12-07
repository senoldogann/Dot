import Foundation
import XCTest

@testable import DotEngine

/// The bot instructions draft's call (item 2149): it sends what the daemon's route takes and reads its answer.
final class InstructionsDraftTests: XCTestCase {
    private var daemon: FakeDaemon!

    override func setUp() async throws { daemon = FakeDaemon(version: "1.0") }

    private func sent(_ method: String, _ path: String) throws -> [String: JSONValue] {
        try JSONDecoder().decode([String: JSONValue].self, from: try XCTUnwrap(daemon.bodies(method, path).last))
    }

    func testADraftCarriesTheNameTheBriefAndEveryAction() async throws {
        let api: DaemonAPI = daemon.api()
        let draft: WrittenInstructions = try await api.writeInstructions(
            InstructionsDraftRequest(name: "Scout", role: "", brief: "Watch my inbox", tools: nil, language: "Turkish"))
        XCTAssertEqual(draft.instructions, "Role\nYou are Scout.")
        XCTAssertEqual(draft.promptVersion, 1)
        XCTAssertEqual(draft.inputTokens, 900)
        let body: [String: JSONValue] = try sent("POST", "/api/agents/instructions")
        XCTAssertEqual(body["name"]?.string, "Scout")
        XCTAssertEqual(body["brief"]?.string, "Watch my inbox")
        XCTAssertEqual(body["language"]?.string, "Turkish")
        XCTAssertEqual(body["tools"], .null, "every action is said as null, which the daemon requires")
    }
}
