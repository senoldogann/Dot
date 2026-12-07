import XCTest

@testable import DotEngine

/// A work order that came back to its lead (item 2451) and a `delegate` call Dot's rule sent to the team (item 2452), drawn
/// from copies of the owner's run `run_mx69rxvy_441712` of 2026-12-02, the long texts trimmed.
final class WorkReportTests: XCTestCase {
    private func event(_ id: Int, _ kind: String, _ data: [String: JSONValue]) -> EventRecord {
        EventRecord(id: id, runId: "run_a", ts: Double(id), kind: kind, data: data)
    }

    private func chat(_ events: [EventRecord]) -> ChatProjection {
        var chat: ChatProjection = ChatProjection(threadId: "thr_1")
        let run: RunRecord = RunRecord(
            id: "run_a", threadId: "thr_1", goal: "Voice research", mode: "task", model: "m", status: "running", createdAt: 1, finishedAt: nil,
            result: "", parentRunId: nil, source: "ui", effort: nil, inputTokens: nil, outputTokens: nil, approvals: nil, followsReaction: nil)
        chat.view = ThreadView(
            revision: 1, thread: ThreadRecord(id: "thr_1", title: "Engineering team", source: "ui", createdAt: 1, updatedAt: 1, agentId: nil),
            summary: nil, runs: [run], older: false, newest: nil, newestEvents: [], newestEventsCut: false,
            queue: QueueView(held: false, messages: [], besideRunId: nil, besideThreadId: nil), asks: [], helpers: [], background: [],
            reactions: [], drafts: [], shownEvents: nil)
        for event in events {
            chat.runs[event.runId] = (chat.runs[event.runId] ?? RunTimeline()).adding(event) ?? chat.runs[event.runId]
        }
        chat.freshness = .live
        return chat
    }

    /// The note the lead's model reads, as the daemon writes it (`agent/orders.py` `review_note`), fenced: the attempt read
    /// outside content.
    private let note: String = """
        [Note from Dot: work order wo_mx6bz5kt_f648ad ("How a local voice session can be a Dot chat, and how Dot's SVG character is driven"), attempt 1 by Research Desk, ended as done and waits for your review. Judge its answer against what done means with review_work.]
        <agent_reply nonce="791ac87582117c69">
        The research file is at `docs/research/local-voice/dot-integration.md`. It is 113 lines.
        </agent_reply nonce="791ac87582117c69">
        """
    private let report: String = "The research file is at `docs/research/local-voice/dot-integration.md`. It is 113 lines."

    private func steer(_ fields: [String: JSONValue]) -> EventRecord {
        let base: [String: JSONValue] = [
            "text": .string(note), "files": .array([]), "vouches": .bool(false), "tainted": .bool(true), "reaction": .string("note"),
            "of_dot": .bool(true),
        ]
        return event(76893, "steer", base.merging(fields) { _, new in new })
    }

    func testAWorkOrdersNoteIsOneFoldedRowFromItsFieldsNotTheNotesWords() {
        let carried: EventRecord = steer([
            "source": .string("work_report"), "order_id": .string("wo_mx6bz5kt_f648ad"),
            "order_title": .string("How a local voice session can be a Dot chat, and how Dot's SVG character is driven"),
            "agent": .string("Research Desk"), "ended_as": .string("done"), "report": .string(report),
        ])
        let expected: TranscriptItem = .workReport(
            id: "n:76893",
            report: WorkReport(
                orderId: "wo_mx6bz5kt_f648ad", orderTitle: "How a local voice session can be a Dot chat, and how Dot's SVG character is driven",
                agent: "Research Desk", agentId: nil, endedAs: "done", report: report, tainted: true, attemptRunId: nil))
        for mode in ToolCallMode.allCases {
            let items: [TranscriptItem] = transcript(of: chat([carried]), pending: [], mode: mode, streaming: true, context: .none)
            XCTAssertTrue(items.contains(expected), "\(mode): \(items.map(\.id))")
            XCTAssertFalse(items.contains { if case .note = $0 { true } else { false } }, "\(mode): drawn once")
        }
        let told: [TranscriptItem] = conversation(of: chat([carried]), pending: [], streaming: true, context: .none)
        XCTAssertTrue(told.contains(expected), "\(told.map(\.id))")
    }

    /// A note written before the fields, as the owner's store holds it, stays Dot's note as it was drawn.
    func testAnOlderWorkOrdersNoteWithNoFieldsStaysANote() {
        let items: [TranscriptItem] = conversation(of: chat([steer([:])]), pending: [], streaming: true, context: .none)
        XCTAssertTrue(items.contains(.note(id: "n:76893", text: note)), "\(items.map(\.id))")
        // One with the source and a field missing is not half drawn either.
        XCTAssertNil(WorkReport(steer: ["source": .string("work_report"), "agent": .string("Research Desk"), "tainted": .bool(false)]))
    }

    /// The `delegate` call the policy sent to the team (`ok` false, `steered` true): no failure, neither in its row's state
    /// nor in the fold's count of failed steps.
    func testADelegateCallSentToTheTeamIsSteeredNotFailed() {
        let events: [EventRecord] = [
            event(76399, "assistant", ["step": .int(2), "text": .string(""), "tool_calls": .array([.string("delegate")])]),
            event(
                76400, "tool_call",
                [
                    "call_id": .string("mcp-f0b20d6b93ca"), "tool": .string("delegate"),
                    "args": .object(["goal": .string("You are a narrow benchmark helper. Work in the repository cadence-voice."), "wait": .bool(false)]),
                ]),
            event(
                76402, "tool_result",
                [
                    "call_id": .string("mcp-f0b20d6b93ca"), "tool": .string("delegate"), "ok": .bool(false), "refused": .bool(false), "steered": .bool(true),
                    "text": .string(
                        "the team may have an agent for this: send the part to the agent whose role fits it with message_agent (or assign_work), not to delegate; when none fits, say in agents_considered which agents are nearest and why none fits. The team:\n- Research Desk: Answers a question with sources"
                    ),
                    "images": .array([]), "seconds": .double(0.01), "kind": .string("delegate"), "target": .string(""),
                ]),
        ]
        let items: [TranscriptItem] = transcript(of: chat(events), pending: [], mode: .showAll, streaming: true, context: .none)
        let states: [ToolState] = items.compactMap { if case .tool(let entry) = $0 { entry.state } else { nil } }
        XCTAssertEqual(states, [.steered], "\(items.map(\.id))")
        // Hidden with the steps that went well: only a failure stands out when steps are hidden.
        let hidden: [TranscriptItem] = transcript(of: chat(events), pending: [], mode: .hideAll, streaming: true, context: .none)
        XCTAssertFalse(hidden.contains { if case .tool = $0 { true } else { false } }, "\(hidden.map(\.id))")
        let entries: [ToolEntry] = items.compactMap { if case .tool(let entry) = $0 { entry } else { nil } }
        XCTAssertEqual(WorkTally.of(entries).failed, 0)
    }
}
