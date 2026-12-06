import XCTest

@testable import DotEngine

/// A Claude Code session renewal has its row (issue 1864): the run's page says its session was renewed, at the step the
/// move came at when the event has one (`at_step`). A renewal as a run starts writes `at_step: null`, and an event written
/// before `at_step` existed has no key: both say the row without a step, as the web's `renewalwords.js` does.
final class SessionRenewalTests: XCTestCase {
    private func chat(_ events: [EventRecord], status: String = "running") -> ChatProjection {
        let run: RunRecord = RunRecord(
            id: "run_a", threadId: "thr_1", goal: "Ship the release", mode: "task", model: "claude_code:opus", status: status,
            createdAt: 1, finishedAt: nil, result: "", parentRunId: nil, source: "ui", effort: nil, inputTokens: nil,
            outputTokens: nil, approvals: nil, followsReaction: nil)
        var chat: ChatProjection = ChatProjection(threadId: "thr_1")
        chat.view = ThreadView(
            revision: 1, thread: ThreadRecord(id: "thr_1", title: "Chat", source: "ui", createdAt: 1, updatedAt: 1, agentId: nil),
            summary: nil, runs: [run], older: false, newest: nil, newestEvents: [], newestEventsCut: false,
            queue: QueueView(held: false, messages: [], besideRunId: nil, besideThreadId: nil), asks: [], helpers: [], background: [],
            reactions: [], drafts: [])
        for event in events {
            chat.runs[event.runId] = (chat.runs[event.runId] ?? RunTimeline()).adding(event) ?? chat.runs[event.runId]
        }
        chat.freshness = .live
        return chat
    }

    /// A `claude_code_session_renewed` event as `renew.py` writes one, with `at_step` only when the test gives it.
    private func renewal(_ id: Int, at_step: JSONValue? = nil, at ts: Double = 2) -> EventRecord {
        var data: [String: JSONValue] = ["tokens": .int(251_000), "note": .string("written"), "renew_tokens": .int(150_000)]
        if let at_step { data["at_step"] = at_step }
        return EventRecord(id: id, runId: "run_a", ts: ts, kind: "claude_code_session_renewed", data: data)
    }

    /// The step each renewal row says, for the rows that are renewals (nil for one that says none).
    private func renewalSteps(_ items: [TranscriptItem]) -> [Int?] {
        items.compactMap { item in
            guard case .sessionRenewed(_, let step) = item else { return nil }
            return .some(step)
        }
    }

    func testARenewalAtAStepIsARowSayingIt() {
        let items: [TranscriptItem] = transcript(
            of: chat([renewal(2, at_step: .int(7))]), pending: [], mode: .showAll, streaming: true, context: .none)
        XCTAssertEqual(items.map(\.id), ["u:run_a", "renew:2"])
        XCTAssertEqual(renewalSteps(items), [7])
    }

    func testARenewalWithNoStepIsARowToo() {
        // A renewal as a run starts writes `at_step: null` (`renew.py`); an event of before `at_step` has no key.
        let items: [TranscriptItem] = transcript(
            of: chat([renewal(2, at_step: .null), renewal(3, at: 3)]), pending: [], mode: .showAll, streaming: true, context: .none)
        XCTAssertEqual(items.map(\.id), ["u:run_a", "renew:2", "renew:3"])
        XCTAssertEqual(renewalSteps(items), [nil, nil])
    }

    func testTheRowShowsInEveryWayOfShowingTheWork() {
        let renewed: ChatProjection = chat([renewal(2, at_step: .int(7))])
        for mode in [ToolCallMode.showAll, .hideSuccessful, .hideAll, .zen] {
            let rows: [Int?] = renewalSteps(transcript(of: renewed, pending: [], mode: mode, streaming: true, context: .none))
            XCTAssertEqual(rows, [7], "\(mode)")
        }
    }
}
