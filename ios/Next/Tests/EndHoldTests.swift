import XCTest

@testable import DotNext

/// The hold on a chat's end while its rows settle late (the owner's report of 2026-12-07, item 2748's second cause): a
/// chat that opened at its end and then grew above it (a picture, a card, a work log group measured late) goes back to
/// its end, once, while it follows and the owner is not scrolling; it never chases the height without end (item 1932).
final class EndHoldTests: XCTestCase {
    func testAChatThatFollowsGoesBackToItsEndAfterLateRowsPushedItAway() {
        var hold: EndHold = EndHold()
        XCTAssertTrue(hold.take(pinned: true, ownerScrolls: false, atEnd: false), "pushed away from the end: a pass")
        XCTAssertEqual(hold.passes, 1)
    }

    func testAChatAtItsEndTakesNoPass() {
        var hold: EndHold = EndHold()
        XCTAssertFalse(hold.take(pinned: true, ownerScrolls: false, atEnd: true))
        XCTAssertEqual(hold.passes, 0, "a pass that was not needed is not counted")
    }

    func testAnOwnerWhoScrolledUpOrIsScrollingIsLeftWhereTheyAre() {
        var hold: EndHold = EndHold()
        XCTAssertFalse(hold.due(pinned: false, ownerScrolls: false), "the follow stopped: the owner went up")
        XCTAssertFalse(hold.take(pinned: false, ownerScrolls: false, atEnd: false))
        XCTAssertFalse(hold.take(pinned: true, ownerScrolls: true, atEnd: false), "a finger on the transcript is the owner's")
        XCTAssertEqual(hold.passes, 0)
    }

    func testTheBudgetEndsTheHoldSoALazyStackNeverLoopsWithoutEnd() {
        var hold: EndHold = EndHold()
        for _ in 0..<EndHold.budget {
            XCTAssertTrue(hold.take(pinned: true, ownerScrolls: false, atEnd: false))
        }
        XCTAssertFalse(hold.due(pinned: true, ownerScrolls: false), "the budget is spent")
        XCTAssertFalse(hold.take(pinned: true, ownerScrolls: false, atEnd: false))
        XCTAssertEqual(hold.passes, EndHold.budget)
        XCTAssertEqual(EndHold(), EndHold(), "a chat that opens starts with a new hold")
    }
}
