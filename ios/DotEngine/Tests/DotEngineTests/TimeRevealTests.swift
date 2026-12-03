import XCTest

@testable import DotEngine

/// Which drag shows the times, how far the rows slide, and the time beside each message (item 2450), as the web's
/// `revealrules.js` and its tests.
final class TimeRevealTests: XCTestCase {
    func testOnlyADragToTheLeftMoreAcrossThanDownShowsTheTimes() {
        XCTAssertEqual(dragIntent(dx: -4, dy: 1), .undecided)
        XCTAssertEqual(dragIntent(dx: -dragSlop, dy: 0), .reveal)
        XCTAssertEqual(dragIntent(dx: -30, dy: 10), .reveal)
        XCTAssertEqual(dragIntent(dx: -30, dy: 25), .other)
        XCTAssertEqual(dragIntent(dx: 30, dy: 0), .other, "a drag to the right quotes or goes back")
        XCTAssertEqual(dragIntent(dx: 2, dy: 40), .other, "a scroll")
    }

    func testTheSlideFollowsTheFingerThenGivesAFifth() {
        XCTAssertEqual(revealOffset(dx: 20), 0)
        XCTAssertEqual(revealOffset(dx: -40), 40)
        XCTAssertEqual(revealOffset(dx: -timeColumnWidth), timeColumnWidth)
        XCTAssertEqual(revealOffset(dx: -timeColumnWidth - 50), timeColumnWidth + 10)
    }

    func testTheClockIsHoursAndMinutesOnTheTwentyFourHourClock() throws {
        let helsinki: TimeZone = try XCTUnwrap(TimeZone(identifier: "Europe/Helsinki"))
        // 2026-12-02 16:43:20 UTC is 18:43 in Helsinki.
        XCTAssertEqual(revealClock(1_796_229_800, timeZone: helsinki), "18:43")
        XCTAssertEqual(revealClock(1_796_229_800, timeZone: try XCTUnwrap(TimeZone(identifier: "UTC"))), "16:43")
        XCTAssertEqual(revealClock(1_796_169_660, timeZone: try XCTUnwrap(TimeZone(identifier: "UTC"))), "00:01")
    }

    func testEachMessageRowHasTheTimeItWasWritten() {
        var chat: ChatProjection = ChatProjection(threadId: "thr_1")
        let run: RunRecord = RunRecord(
            id: "run_a", threadId: "thr_1", goal: "Book the car service", mode: "task", model: "m", status: "done", createdAt: 100, finishedAt: 160,
            result: "Booked.", parentRunId: nil, source: "ui", effort: nil, inputTokens: nil, outputTokens: nil, approvals: nil, followsReaction: nil)
        chat.view = ThreadView(
            revision: 1, thread: ThreadRecord(id: "thr_1", title: "Chat", source: "ui", createdAt: 100, updatedAt: 160, agentId: nil),
            summary: nil, runs: [run], older: false, newest: nil, newestEvents: [], newestEventsCut: false,
            queue: QueueView(held: false, messages: [], besideRunId: nil, besideThreadId: nil), asks: [], helpers: [], background: [],
            reactions: [], drafts: [])
        var timeline: RunTimeline = RunTimeline()
        for event in [
            EventRecord(id: 7, runId: "run_a", ts: 120, kind: "assistant", data: ["step": .int(1)]),
            EventRecord(id: 8, runId: "run_a", ts: 130, kind: "steer", data: [:]),
            EventRecord(id: 9, runId: "run_a", ts: 102, kind: "first_words", data: [:]),
        ] {
            timeline = timeline.adding(event) ?? timeline
        }
        chat.runs["run_a"] = timeline
        chat.runs["run_b"] = RunTimeline().adding(EventRecord(id: 20, runId: "run_b", ts: 150, kind: "run_finished", data: [:]))
        XCTAssertEqual(messageTime(of: "u:run_a", in: chat), 100, "your goal, when its run began")
        XCTAssertEqual(messageTime(of: "a:7", in: chat), 120)
        XCTAssertEqual(messageTime(of: "s:8", in: chat), 130, "a message sent into the run")
        XCTAssertEqual(messageTime(of: "r:run_a", in: chat), 160, "the answer, when its run ended")
        XCTAssertEqual(messageTime(of: "fw:run_a", in: chat), 102)
        XCTAssertEqual(messageTime(of: "as:run_b", in: chat), 150, "a bot's answer, when its run ended")
        XCTAssertNil(messageTime(of: "t:call_1", in: chat), "a step is no message")
        XCTAssertNil(messageTime(of: "p:key_1", in: chat), "the phone's message not on the Mac yet")
        XCTAssertNil(messageTime(of: "a:99", in: chat))
    }
}
