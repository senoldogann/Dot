import Foundation
import XCTest

@testable import DotEngine

/// The saved outputs on the wire (item 2870): the daemon's shapes decode, each call goes to its route with the body the
/// daemon reads, and a restore of a revision that is no longer the one the owner saw is told apart (409).
final class SavedRoutesTests: XCTestCase {
    private func output(_ revision: Int, page: String, pinned: String = "null") -> String {
        """
        {"id":"saved_1","thread_id":"thr_1","title":"Plan","kind":"page","pinned_at":\(pinned),"created_at":1800000000.5,"updated_at":1800000100.5,"revision":\(revision),"page_id":"\(page)"}
        """
    }

    private func revision(_ number: Int, page: String, source: String, run: String = "null") -> String {
        """
        {"output_id":"saved_1","revision":\(number),"page_id":"\(page)","run_id":\(run),"source":"\(source)","created_at":1800000000.5}
        """
    }

    private let first: String = "page_" + String(repeating: "a", count: 24)
    private let second: String = "page_" + String(repeating: "b", count: 24)

    func testTheListDetailPinAndSaveShapesDecode() async throws {
        let daemon = FakeDaemon(version: "1")
        daemon.failNext("GET", path: "/api/saved", status: 200, body: "[\(output(2, page: second, pinned: "1800000200"))]")
        daemon.failNext("POST", path: "/api/saved", status: 201, body: output(1, page: first))
        let detail: String = #"{"output":\#(output(2, page: second)),"revisions":[\#(revision(2, page: second, source: "update", run: "\"run_1\"")),\#(revision(1, page: first, source: "save"))]}"#
        daemon.failNext("GET", path: "/api/saved/saved_1", status: 200, body: detail)
        daemon.failNext("PATCH", path: "/api/saved/saved_1", status: 200, body: output(2, page: second, pinned: "1800000300"))

        let api: DaemonAPI = daemon.api()
        let listed: [SavedOutput] = try await api.savedOutputs()
        XCTAssertEqual(listed.map(\.title), ["Plan"])
        XCTAssertTrue(try XCTUnwrap(listed.first).pinned)
        let saved: SavedOutput = try await api.savePage(first)
        XCTAssertEqual(saved.pageId, first)
        XCTAssertFalse(saved.pinned)
        let full: SavedOutputDetail = try await api.savedDetail("saved_1")
        XCTAssertEqual(full.revisions.map(\.revision), [2, 1], "the newest first, as the daemon sends them")
        XCTAssertEqual(full.revisions.map(\.source), ["update", "save"])
        XCTAssertEqual(full.revisions.first?.runId, "run_1")
        XCTAssertNil(full.revisions.last?.runId)
        let pinned: SavedOutput = try await api.pinSaved("saved_1", pinned: true)
        XCTAssertTrue(pinned.pinned)

        func body(_ method: String, _ part: String) throws -> [String: String] {
            try JSONDecoder().decode([String: String].self, from: try XCTUnwrap(daemon.bodies(method, part).last))
        }
        XCTAssertEqual(try body("POST", "/api/saved"), ["page_id": first])
        let pin: [String: Bool] = try JSONDecoder().decode([String: Bool].self, from: try XCTUnwrap(daemon.bodies("PATCH", "/api/saved/saved_1").last))
        XCTAssertEqual(pin, ["pinned": true])
    }

    func testASearchAndAPageCheckAskWithTheirQuery() async throws {
        let daemon = FakeDaemon(version: "1")
        daemon.failNext("GET", path: "/api/saved", status: 200, body: "[]")
        daemon.failNext("GET", path: "/api/saved", status: 200, body: "[]")
        let api: DaemonAPI = daemon.api()
        _ = try await api.savedOutputs(matching: "plan b")
        _ = try await api.savedOutputs(ofPage: first)
        let asked: [[String: String]] = daemon.requests.filter { $0.path == "/api/saved" }.map(\.query)
        XCTAssertEqual(asked, [["q": "plan b"], ["page_id": first]])
    }

    func testARestoreSendsTheRevisionAndTheOneSeenAsCurrentAndAStaleOneIsA409() async throws {
        let daemon = FakeDaemon(version: "1")
        let restored: String = #"{"output":\#(output(3, page: first)),"revisions":[\#(revision(3, page: "page_" + String(repeating: "c", count: 24), source: "restore")),\#(revision(2, page: second, source: "update")),\#(revision(1, page: first, source: "save"))]}"#
        daemon.failNext("POST", path: "/api/saved/saved_1/restore", status: 200, body: restored)
        daemon.failNext("POST", path: "/api/saved/saved_1/restore", status: 409, body: #"{"message":"The saved page changed.","context":{}}"#)
        let api: DaemonAPI = daemon.api()

        let done: SavedOutputDetail = try await api.restoreSaved("saved_1", revision: 1, expected: 2)
        XCTAssertEqual(done.output.revision, 3)
        XCTAssertEqual(done.revisions.count, 3, "no revision is removed")
        let sent: [String: Int] = try JSONDecoder().decode([String: Int].self, from: try XCTUnwrap(daemon.bodies("POST", "/restore").first))
        XCTAssertEqual(sent, ["revision": 1, "expected_revision": 2])

        do throws(DaemonRequestError) {
            _ = try await api.restoreSaved("saved_1", revision: 1, expected: 2)
            XCTFail("a restore of a page that changed meanwhile is refused")
        } catch {
            XCTAssertEqual(error.statusCode, 409)
        }
    }

    func testADeleteGoesToTheOutputAndAPageIsNamedByAnIdOfThePagesShape() async throws {
        let daemon = FakeDaemon(version: "1")
        daemon.failNext("DELETE", path: "/api/saved/saved_1", status: 204, body: "")
        try await daemon.api().deleteSaved("saved_1")
        XCTAssertEqual(daemon.requests.last?.method, "DELETE")

        XCTAssertEqual(ShownPage(id: first, title: "Plan")?.id, first)
        XCTAssertNil(ShownPage(id: "saved_1", title: "Plan"), "a saved output's id is no page")
        XCTAssertNil(ShownPage(id: first, title: ""))
    }
}
