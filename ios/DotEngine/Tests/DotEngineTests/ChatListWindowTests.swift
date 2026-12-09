import XCTest

@testable import DotEngine

final class ChatListWindowTests: XCTestCase {
    func testTheWindowGrowsByAHundredUpToWhatTheMacAnswers() {
        XCTAssertEqual(ChatListWindow.next(after: 100), 200)
        XCTAssertEqual(ChatListWindow.next(after: 400), 500)
        XCTAssertEqual(ChatListWindow.next(after: 500), 500)
    }

    func testShowMoreIsOfferedOnlyWhileTheListCameBackFullAndCanGrow() {
        XCTAssertTrue(ChatListWindow.mayHaveMore(shown: 100, limit: 100))
        XCTAssertFalse(ChatListWindow.mayHaveMore(shown: 37, limit: 100), "a list that came back short holds every chat")
        XCTAssertTrue(ChatListWindow.mayHaveMore(shown: 200, limit: 200))
        XCTAssertFalse(ChatListWindow.mayHaveMore(shown: 500, limit: 500), "the Mac answers no more than 500")
    }
}
