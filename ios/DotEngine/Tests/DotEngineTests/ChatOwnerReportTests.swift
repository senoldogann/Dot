import XCTest

@testable import DotEngine

/// The owner's report of 2026-11-28 on DotNext: a queued message says whether it may run as a task of its own (item
/// 2131), a message that goes puts the keyboard away (item 2133), and a removed message leaves the queue sheet (item 2134).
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

    func testTheQueueSheetHidesARemovedMessageUntilTheMacDropsItAndShowsARefusedOne() {
        let first: QueuedMessageView = QueuedMessageView(id: "q1", threadId: "thr_1", position: 1, text: "First", createdAt: 1, source: "phone")
        let second: QueuedMessageView = QueuedMessageView(id: "q2", threadId: "thr_1", position: 2, text: "Second", createdAt: 2, source: "phone")
        var removal: OutboxItem = OutboxItem(id: "o1", action: .removeQueued(thread: "thr_1", message: "q1"), createdAt: 3)
        XCTAssertEqual(shownQueue([first, second], leaving: ["q1"], outbox: [removal]).map(\.id), ["q2"], "hidden while the removal is on its way")
        XCTAssertEqual(shownQueue([first, second], leaving: ["q1"], outbox: []).map(\.id), ["q2"], "hidden until the Mac's queue drops it")
        removal.phase = .failed
        XCTAssertEqual(shownQueue([first, second], leaving: ["q1"], outbox: [removal]).map(\.id), ["q1", "q2"], "the Mac refused it: it shows again")
        let again: OutboxItem = OutboxItem(id: "o2", action: .removeQueued(thread: "thr_1", message: "q1"), createdAt: 4)
        XCTAssertEqual(shownQueue([first, second], leaving: ["q1"], outbox: [removal, again]).map(\.id), ["q2"], "removed again: hidden again")
    }
}
