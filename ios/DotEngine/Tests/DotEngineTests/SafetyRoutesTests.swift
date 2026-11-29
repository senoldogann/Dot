import Foundation
import XCTest

@testable import DotEngine

/// The global settings the phone gained (items 2205-2207): each call sends what the daemon's route takes and reads its
/// answer.
final class SafetyRoutesTests: XCTestCase {
    private var daemon: FakeDaemon!

    override func setUp() async throws { daemon = FakeDaemon(version: "1.0") }

    private func sent(_ method: String, _ path: String) throws -> [String: JSONValue] {
        try JSONDecoder().decode([String: JSONValue].self, from: try XCTUnwrap(daemon.bodies(method, path).last))
    }

    func testTheSandboxAndTheExtraCheckerAreReadAndSwitchedOn() async throws {
        let api: DaemonAPI = daemon.api()
        let sandbox: SandboxView = try await api.sandbox()
        XCTAssertFalse(sandbox.sandbox)
        let switched: SandboxView = try await api.switchSandboxOn()
        XCTAssertTrue(switched.sandbox)
        XCTAssertEqual(try sent("PUT", "/api/shell/sandbox")["sandbox"]?.bool, true)
        let judge: JudgeView = try await api.judge()
        XCTAssertFalse(judge.on)
        XCTAssertEqual(judge.keyName, "TYPESAFE_API_KEY")
        let on: JudgeView = try await api.switchJudgeOn()
        XCTAssertTrue(on.on)
        XCTAssertEqual(try sent("PUT", "/api/judge")["provider"]?.string, "typesafe")
    }

    func testAContextSizeIsChosenAndTheDefaultIsSentAsNull() async throws {
        let api: DaemonAPI = daemon.api()
        let chosen: ModelOption = try await api.setContextSize(model: "openai:big", tokens: 128000)
        XCTAssertEqual(chosen.context?.chosen, 128000)
        XCTAssertEqual(chosen.context?.sizes, [64000, 128000, 200000])
        XCTAssertEqual(try sent("PUT", "/api/models/context")["tokens"]?.int, 128000)
        let reset: ModelOption = try await api.setContextSize(model: "openai:big", tokens: nil)
        XCTAssertNil(reset.context?.chosen)
        XCTAssertEqual(reset.context?.defaultTokens, 96000)
        let body: [String: JSONValue] = try sent("PUT", "/api/models/context")
        XCTAssertEqual(body["tokens"], .null, "the default is said as null, which the daemon requires as a key")
        XCTAssertEqual(body["model"]?.string, "openai:big")
    }

    func testDotAppsStartAtLoginAndLanguageAreWrittenOneAtATime() async throws {
        let api: DaemonAPI = daemon.api()
        let read: DesktopAppView = try await api.desktopApp()
        XCTAssertTrue(read.startAtLogin)
        let off: DesktopAppView = try await api.setDesktopAppStartAtLogin(false)
        XCTAssertFalse(off.startAtLogin)
        XCTAssertEqual(try sent("PUT", "/api/desktop-app").keys.sorted(), ["start_at_login"], "the language is left as it is")
        let turkish: DesktopAppView = try await api.setDesktopAppLanguage("tr")
        XCTAssertEqual(turkish.language, "tr")
        XCTAssertEqual(try sent("PUT", "/api/desktop-app").keys.sorted(), ["language"])
    }
}
