import Foundation
import XCTest

@testable import DotEngine

/// One of the owner's bots whose run ended failed or stopped is one line of the chat that handed it the part (item
/// 2719, the web's "<bot> failed" and "<bot> was stopped"), built from the helper view the chat holds (item 2738): the
/// helper's row is no line of the chat (item 2677), and such a run has no answer of its own. The chat's window need not
/// hold the helper's events, as a chat opened again may not. A helper of a bot's own run, a run that ended well and a
/// work order's attempt that its report tells have none.
final class AgentEndedTests: XCTestCase {
    private func helper(_ run: String, name: String?, status: String, at: Double) -> HelperView {
        HelperView(
            runId: run, parentRunId: "run_lead", threadId: "thr_\(run)", agentId: "agt_\(run)", agentName: name, title: "Part",
            status: status, startedAt: 1, finishedAt: at, provider: "dot", model: "m", effort: nil, step: nil, blocking: false,
            stop: "/api/runs/\(run)/cancel")
    }

    private var chat: ChatProjection {
        let lead: RunRecord = RunRecord(
            id: "run_lead", threadId: "thr_1", goal: "Write the launch post", mode: "task", model: "m", status: "done", createdAt: 1,
            finishedAt: 40, result: "Here is the post.", parentRunId: nil, source: "ui", effort: nil, inputTokens: nil, outputTokens: nil,
            approvals: nil, followsReaction: nil)
        var chat: ChatProjection = ChatProjection(threadId: "thr_1")
        chat.view = ThreadView(
            revision: 1, thread: ThreadRecord(id: "thr_1", title: "Launch", source: "ui", createdAt: 1, updatedAt: 1, agentId: nil),
            summary: nil, runs: [lead], older: false, newest: nil, newestEvents: [], newestEventsCut: false,
            queue: QueueView(held: false, messages: [], besideRunId: nil, besideThreadId: nil), asks: [],
            helpers: [
                helper("run_failed", name: "Scout", status: "failed", at: 20),
                helper("run_stopped", name: "Copy Editor", status: "cancelled", at: 21),
                helper("run_done", name: "Scout", status: "done", at: 22),
                helper("run_plain", name: nil, status: "failed", at: 23),
                helper("run_reported", name: "Research Desk", status: "failed", at: 24),
            ], background: [], reactions: [], drafts: [], shownEvents: nil)
        let report: [String: JSONValue] = [
            "text": .string("[Note from Dot: work order wo_1 ...]"), "files": .array([]), "vouches": .bool(false), "tainted": .bool(true),
            "reaction": .string("note"), "of_dot": .bool(true), "source": .string("work_report"), "order_id": .string("wo_1"),
            "order_title": .string("Market numbers"), "agent": .string("Research Desk"), "ended_as": .string("failed"),
            "report": .string(""), "attempt_run_id": .string("run_reported"),
        ]
        // The chat's runs hold the lead's alone: none of the helpers' own, which a chat opened again may not have read.
        chat.runs = [
            "run_lead": RunTimeline().adding(EventRecord(id: 30, runId: "run_lead", ts: 30, kind: "steer", data: report))!.adding(
                EventRecord(id: 40, runId: "run_lead", ts: 40, kind: "run_finished", data: ["status": .string("done"), "result": .string("Here is the post.")]))!
        ]
        chat.freshness = .live
        return chat
    }

    func testABotsRunThatFailedOrWasStoppedIsOneLineInEveryWayOfShowingTheWork() {
        let shown: [[TranscriptItem]] =
            ToolCallMode.allCases.map { transcript(of: chat, pending: [], mode: $0, streaming: true, context: .none) }
            + [conversation(of: chat, pending: [], streaming: true, context: .none)]
        for items in shown {
            let lines: [TranscriptItem] = items.filter { if case .agentEnded = $0 { true } else { false } }
            XCTAssertEqual(
                lines, [.agentEnded(id: "ae:run_failed", agentName: "Scout", status: "failed"), .agentEnded(id: "ae:run_stopped", agentName: "Copy Editor", status: "cancelled")])
            XCTAssertTrue(items.contains { if case .workReport = $0 { true } else { false } }, "the report tells its attempt, with no line of its own")
        }
    }
}
