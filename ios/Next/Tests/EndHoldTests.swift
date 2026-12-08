import XCTest

@testable import DotNext

/// The hold on a chat's end while its rows settle late (the owner's report of 2026-12-07, item 2748's second cause): a
/// chat that opened at its end and then grew above it (a picture, a card, a work log group measured late) goes back to
/// its end, once, while it follows and the owner is not scrolling; it never chases the height without end (item 1932),
/// and a move of the height while the end was already away (the composer grew a line) takes no pass.
final class EndHoldTests: XCTestCase {
    func testAChatThatFollowsGoesBackToItsEndAfterLateRowsPushedItAway() {
        var hold: EndHold = EndHold()
        XCTAssertTrue(hold.moved(endWasInSight: true, pinned: true, ownerScrolls: false), "a late row moved the height at the end")
        XCTAssertTrue(hold.take(pinned: true, ownerScrolls: false, atEnd: false), "pushed away from the end: a pass")
        XCTAssertEqual(hold.passes, 1)
        XCTAssertFalse(hold.armed, "the pass disarms the hold")
    }

    func testAnArmedHoldWaitsUntilTheHeightStopsMoving() {
        var hold: EndHold = EndHold()
        XCTAssertTrue(hold.moved(endWasInSight: true, pinned: true, ownerScrolls: false))
        XCTAssertTrue(hold.moved(endWasInSight: false, pinned: true, ownerScrolls: false), "the next move of a settling row restarts the wait")
        XCTAssertTrue(hold.take(pinned: true, ownerScrolls: false, atEnd: false))
        XCTAssertEqual(hold.passes, 1, "one pass once the height stood still")
    }

    func testAChatAtItsEndTakesNoPass() {
        var hold: EndHold = EndHold()
        XCTAssertTrue(hold.moved(endWasInSight: true, pinned: true, ownerScrolls: false))
        XCTAssertFalse(hold.take(pinned: true, ownerScrolls: false, atEnd: true))
        XCTAssertEqual(hold.passes, 0, "a pass that was not needed is not counted")
        XCTAssertFalse(hold.armed)
    }

    /// Typing in the composer: each new line moves the end out of sight, then the lazy stack measures the rows that come
    /// into sight and the height moves. Neither is a late row, and a pass would scroll and draw the chat screen again
    /// (ios.yml run 48135454002, `testTypingDoesNotDrawTheChatAgain`).
    func testAMoveWhileTheEndWasAlreadyAwayTakesNoPass() {
        var hold: EndHold = EndHold()
        XCTAssertFalse(hold.moved(endWasInSight: false, pinned: true, ownerScrolls: false))
        XCTAssertFalse(hold.take(pinned: true, ownerScrolls: false, atEnd: false))
        XCTAssertEqual(hold.passes, 0)
    }

    func testAnOwnerWhoScrolledUpOrIsScrollingIsLeftWhereTheyAre() {
        var hold: EndHold = EndHold()
        XCTAssertFalse(hold.due(pinned: false, ownerScrolls: false), "the follow stopped: the owner went up")
        XCTAssertFalse(hold.moved(endWasInSight: true, pinned: false, ownerScrolls: false))
        XCTAssertFalse(hold.take(pinned: false, ownerScrolls: false, atEnd: false))
        XCTAssertFalse(hold.moved(endWasInSight: true, pinned: true, ownerScrolls: true), "a finger on the transcript is the owner's")
        XCTAssertFalse(hold.take(pinned: true, ownerScrolls: true, atEnd: false))
        XCTAssertTrue(hold.moved(endWasInSight: true, pinned: true, ownerScrolls: false), "armed before the finger came")
        XCTAssertFalse(hold.take(pinned: true, ownerScrolls: true, atEnd: false), "a finger that came during the wait keeps the pass away")
        XCTAssertTrue(hold.moved(endWasInSight: true, pinned: true, ownerScrolls: false))
        XCTAssertFalse(hold.take(pinned: false, ownerScrolls: false, atEnd: false), "an owner who went up during the wait is left there")
        XCTAssertEqual(hold.passes, 0)
    }

    func testTheBudgetEndsTheHoldSoALazyStackNeverLoopsWithoutEnd() {
        var hold: EndHold = EndHold()
        for _ in 0..<EndHold.budget {
            XCTAssertTrue(hold.moved(endWasInSight: true, pinned: true, ownerScrolls: false))
            XCTAssertTrue(hold.take(pinned: true, ownerScrolls: false, atEnd: false))
        }
        XCTAssertFalse(hold.due(pinned: true, ownerScrolls: false), "the budget is spent")
        XCTAssertFalse(hold.moved(endWasInSight: true, pinned: true, ownerScrolls: false))
        XCTAssertFalse(hold.take(pinned: true, ownerScrolls: false, atEnd: false))
        XCTAssertEqual(hold.passes, EndHold.budget)
        XCTAssertEqual(EndHold(), EndHold(), "a chat that opens starts with a new hold")
    }
}
