import Foundation
import XCTest

@testable import DotEngine

/// Channels, keeping the Mac awake and Web search on the phone (items 2208-2210): each call sends what the daemon's
/// route takes and reads its answer.
final class ReachRoutesTests: XCTestCase {
    private var daemon: FakeDaemon!

    override func setUp() async throws { daemon = FakeDaemon(version: "1.0") }

    private func sent(_ method: String, _ path: String) throws -> [String: JSONValue] {
        try JSONDecoder().decode([String: JSONValue].self, from: try XCTUnwrap(daemon.bodies(method, path).last))
    }

    func testTheChannelsAreReadCheckedAndTheProgressSwitched() async throws {
        let api: DaemonAPI = daemon.api()
        let read: ChannelsView = try await api.channels()
        XCTAssertTrue(read.imessage.on)
        XCTAssertEqual(read.imessage.handles, ["+358401234567"])
        XCTAssertEqual(read.imessage.chatRunId, "run_im")
        let checked: ChannelsView = try await api.checkImessage()
        XCTAssertTrue(checked.progress)
        let quiet: ChannelsView = try await api.setChannelProgress(false)
        XCTAssertFalse(quiet.progress)
        XCTAssertEqual(try sent("POST", "/api/channels/progress")["on"]?.bool, false)
    }

    func testKeepingTheMacAwakeIsSwitched() async throws {
        let api: DaemonAPI = daemon.api()
        let awake: PhoneSetupView = try await api.setKeepAwake(true)
        XCTAssertTrue(awake.keepAwake)
        XCTAssertEqual(try sent("POST", "/api/phone/awake")["on"]?.bool, true)
    }

    func testTheSearchOrderIsMovedAKeySavedAndAnEngineTried() async throws {
        let api: DaemonAPI = daemon.api()
        let read: WebSearchView = try await api.webSearch()
        let order: [String] = read.engines.filter(\.on).map(\.engine)
        XCTAssertEqual(order, ["web_research", "brave_api"])
        let moved: [String] = movedOrder(order, engine: "brave_api", offset: -1)
        XCTAssertEqual(moved, ["brave_api", "web_research"])
        let saved: WebSearchView = try await api.setSearchOrder(moved)
        XCTAssertEqual(saved.engines.filter(\.on).map(\.engine), moved)
        XCTAssertEqual(try sent("PUT", "/api/web/search/order")["order"]?.array?.compactMap(\.string), moved)
        let keyed: WebSearchView = try await api.saveSearchKey("brave_api", value: "secret-1234")
        XCTAssertEqual(keyed.engines.first { $0.engine == "brave_api" }?.keyTail, "1234")
        XCTAssertEqual(try sent("POST", "/api/web/search/keys/brave_api")["value"]?.string, "secret-1234")
        let tried: SearchTryView = try await api.tryEngine("web_research")
        XCTAssertTrue(tried.ok)
    }

    func testAMoveStaysWithinTheList() {
        XCTAssertEqual(movedOrder(["a", "b"], engine: "a", offset: -1), ["a", "b"])
        XCTAssertEqual(movedOrder(["a", "b"], engine: "b", offset: 1), ["a", "b"])
        XCTAssertEqual(movedOrder(["a", "b", "c"], engine: "a", offset: 1), ["b", "a", "c"])
        XCTAssertEqual(movedOrder(["a"], engine: "z", offset: 1), ["a"])
    }
}
