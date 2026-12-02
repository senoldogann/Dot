import XCTest

@testable import DotEngine

/// Where a held message stands (item 2449), as the web's `messagefocus.js` and its tests.
final class MessageFocusPlacementTests: XCTestCase {
    private func place(top: Double, height: Double, bar: Double, menu: Double) -> FocusPlacement {
        focusPlacement(top: top, height: height, bar: bar, menu: menu, gap: 8, viewTop: 12, viewBottom: 832)
    }

    func testAHeldMessageThatFitsStaysWhereItWasItsReactionsOverIt() {
        XCTAssertEqual(place(top: 300, height: 100, bar: 52, menu: 200), FocusPlacement(top: 240, messageHeight: 100))
    }

    func testAMessageNearAnEdgeMovesJustEnough() {
        // 52 + 8 + 100 + 8 + 200 = 368 tall: from 464 it ends at the screen's foot.
        XCTAssertEqual(place(top: 700, height: 100, bar: 52, menu: 200), FocusPlacement(top: 464, messageHeight: 100))
        XCTAssertEqual(place(top: 20, height: 100, bar: 52, menu: 200), FocusPlacement(top: 12, messageHeight: 100))
    }

    func testAMessageTallerThanTheRoomIsShownFromItsStart() {
        XCTAssertEqual(place(top: -400, height: 2000, bar: 52, menu: 200), FocusPlacement(top: 12, messageHeight: 552))
    }

    func testYourMessageHasNoRoomKeptForReactions() {
        XCTAssertEqual(place(top: 300, height: 60, bar: 0, menu: 150), FocusPlacement(top: 300, messageHeight: 60))
    }
}
