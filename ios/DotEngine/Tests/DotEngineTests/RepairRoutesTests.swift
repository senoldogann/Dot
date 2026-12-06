import XCTest

@testable import DotEngine

final class RepairRoutesTests: XCTestCase {
    func testReadsTheBookOfProblemsAndLooksAtTheRecordNow() async throws {
        let daemon = FakeDaemon(version: "1")
        let before = #"{"time":"05:30","least_seen":2,"looked_at":null,"problems":[]}"#
        let after = #"{"time":"05:30","least_seen":2,"looked_at":1796000000.5,"problems":[{"id":"p1","kind":"stall","title":"A browser stopped responding","evidence":["Browser did not answer."],"count":3,"first_at":1795900000.0,"last_at":1795990000.0,"open":true,"note":"Seen on the 3rd."},{"id":"p2","kind":"tool_error","title":"A tool failed","evidence":[],"count":2,"first_at":1795800000.0,"last_at":1795810000.0,"open":false,"note":""}]}"#
        daemon.failNext("GET", path: "/api/repair", status: 200, body: before)
        daemon.failNext("POST", path: "/api/repair/look", status: 200, body: after)
        let api: DaemonAPI = daemon.api()
        let read: RepairView = try await api.repair()
        XCTAssertEqual(read.time, "05:30")
        XCTAssertEqual(read.leastSeen, 2)
        XCTAssertNil(read.lookedAt, "a record never looked at has no time")
        XCTAssertTrue(read.problems.isEmpty)
        let looked: RepairView = try await api.repairLook()
        XCTAssertEqual(looked.lookedAt, 1796000000.5)
        XCTAssertEqual(looked.problems.map(\.id), ["p1", "p2"])
        XCTAssertEqual(looked.problems[0].evidence, ["Browser did not answer."])
        XCTAssertEqual(looked.problems[0].count, 3)
        XCTAssertEqual(looked.problems[0].lastAt, 1795990000.0)
        XCTAssertTrue(looked.problems[0].open)
        XCTAssertFalse(looked.problems[1].open)
    }
}
