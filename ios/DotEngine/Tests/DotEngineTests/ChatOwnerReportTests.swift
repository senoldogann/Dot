import XCTest

@testable import DotEngine

/// The owner's report of 2026-11-28 on DotNext: a queued message says whether it may run as a task of its own (item
/// 2131), and a message that goes puts the keyboard away (item 2133).
final class ChatOwnerReportTests: XCTestCase {
    func testAQueuedMessageSaysWhetherItMayRunSeparatelyAndAnOlderMacSaysItMayNot() throws {
        let decoder: JSONDecoder = JSONDecoder()
        let now: QueuedMessageView = try decoder.decode(
            QueuedMessageView.self,
            from: Data(#"{"id":"que_1","thread_id":"thr_1","position":1,"text":"Plan the trip","created_at":1,"source":"ui","separate":true}"#.utf8))
        XCTAssertTrue(now.separate, "a plain message of a chat that may run several tasks")
        let older: QueuedMessageView = try decoder.decode(
            QueuedMessageView.self,
            from: Data(#"{"id":"que_1","thread_id":"thr_1","position":1,"text":"Plan the trip","created_at":1,"source":"ui"}"#.utf8))
        XCTAssertFalse(older.separate, "a Mac before item 2131 offers no Run separately")
    }

    func testAMessageThatGoesPutsTheKeyboardAwayAndAStopOrTheRecorderDoesNot() {
        for action: ComposerAction in [.send, .queue, .steer, .confirmEdit] {
            XCTAssertTrue(putsKeyboardAway(action, recording: false), "\(action) sends the owner's words")
            XCTAssertFalse(putsKeyboardAway(action, recording: true), "\(action) while the recorder is up: its words are not in the field yet")
        }
        XCTAssertFalse(putsKeyboardAway(.stop, recording: false), "a Stop sends nothing")
    }
}
