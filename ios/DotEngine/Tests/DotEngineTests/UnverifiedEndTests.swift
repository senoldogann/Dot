import Foundation
import XCTest

@testable import DotEngine

/// A run that ended not verified (item 2096): the chat's row carries the reason, and only a failed run with it reads so.
final class UnverifiedEndTests: XCTestCase {
    private let row: String = #"""
        {"id":"t1","title":"Report","source":"ui","created_at":1,"updated_at":2,"pinned_at":null,"run_count":1,
         "latest_run_id":"r1","latest_status":"failed","latest_created_at":1,"unread":true,"actor_id":null,
         "last_message":"Wrote report.md","last_role":"assistant","latest_end_reason":"unverified"}
        """#

    func testTheRowCarriesTheReasonAndAnOlderDaemonsRowHasNone() throws {
        let summary: ThreadSummary = try JSONDecoder().decode(ThreadSummary.self, from: Data(row.utf8))
        XCTAssertEqual(summary.latestEndReason, "unverified")
        XCTAssertTrue(endedUnverified(status: summary.latestStatus, endReason: summary.latestEndReason))
        let older: String = row.replacingOccurrences(of: #","latest_end_reason":"unverified""#, with: "")
        let old: ThreadSummary = try JSONDecoder().decode(ThreadSummary.self, from: Data(older.utf8))
        XCTAssertNil(old.latestEndReason)
        XCTAssertFalse(endedUnverified(status: old.latestStatus, endReason: old.latestEndReason))
    }

    func testOnlyAFailedRunWithTheReasonEndedNotVerified() {
        XCTAssertFalse(endedUnverified(status: "done", endReason: "unverified"))
        // An end the goal check did not accept is not verified too (item 2249), not "The run failed".
        XCTAssertTrue(endedUnverified(status: "failed", endReason: "goal_check_refused"))
        XCTAssertTrue(endedUnverified(status: "failed", endReason: "goal_check_unavailable"))
        XCTAssertTrue(endedUnverified(status: "failed", endReason: "unmet_evidence"))
        XCTAssertTrue(endedUnverified(status: "failed", endReason: "provider_refusal"))
        XCTAssertTrue(endedUnverified(status: "failed", endReason: "malformed_verdict"))
        XCTAssertTrue(endedUnverified(status: "failed", endReason: "unavailable"))
        XCTAssertFalse(endedUnverified(status: "failed", endReason: nil))
    }

    /// Each cause of an end the goal check did not accept is told apart, as the web tells it (item 2502).
    func testEachCauseOfTheGoalCheckIsToldApart() {
        XCTAssertEqual(unverifiedCause(endReason: "unmet_evidence"), .unmetEvidence)
        XCTAssertEqual(unverifiedCause(endReason: "provider_refusal"), .providerRefusal)
        XCTAssertEqual(unverifiedCause(endReason: "malformed_verdict"), .malformedVerdict)
        XCTAssertEqual(unverifiedCause(endReason: "unavailable"), .unavailable)
        XCTAssertEqual(unverifiedCause(endReason: "goal_check_unavailable"), .unavailable)
        XCTAssertNil(unverifiedCause(endReason: "goal_check_refused"))
        XCTAssertNil(unverifiedCause(endReason: "unverified"))
        XCTAssertNil(unverifiedCause(endReason: nil))
    }
}
