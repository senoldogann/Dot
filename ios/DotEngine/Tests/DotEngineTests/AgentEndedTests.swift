import Foundation
import XCTest

@testable import DotEngine

/// One of the owner's bots whose run ended failed or stopped is one line of the chat that handed it the part (item
/// 2719, the web's "<bot> failed" and "<bot> was stopped"): the helper's row is no line of the chat (item 2677), and such a
/// run has no answer of its own. A helper of a bot's own run, a run that ended well and a work order's attempt that its
/// report tells have none.
final class AgentEndedTests: XCTestCase {
    private func helper(_ run: String) -> HelperView {
        HelperView(
            runId: run, parentRunId: "run_lead", threadId: "thr_\(run)", agentId: "agt_\(run)", title: "Part", status: "done", startedAt: 1,
            finishedAt: 25, provider: "dot", model: "m", effort: nil, step: nil, blocking: false, stop: "/api/runs/\(run)/cancel")
    }

    /// A run's events: queued by the message that named `agent` (`nil`: a helper of a bot's own run, which names none),
    /// finished as `status` at `at`.
    private func finished(_ run: String, agent: String?, status: String, at: Double) -> RunTimeline {
        let queued: EventRecord = EventRecord(
            id: Int(at) * 10, runId: run, ts: 2, kind: "run_queued", data: ["agent_name": agent.map(JSONValue.string) ?? JSONValue.null])
        let ended: EventRecord = EventRecord(
            id: Int(at) * 10 + 1, runId: run, ts: at, kind: "run_finished", data: ["status": .string(status), "result": .string("")])
        return RunTimeline().adding(queued)!.adding(ended)!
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
            helpers: ["run_failed", "run_stopped", "run_done", "run_plain", "run_reported"].map(helper), background: [], reactions: [],
            drafts: [], shownEvents: nil)
        let report: [String: JSONValue] = [
            "text": .string("[Note from Dot: work order wo_1 ...]"), "files": .array([]), "vouches": .bool(false), "tainted": .bool(true),
            "reaction": .string("note"), "of_dot": .bool(true), "source": .string("work_report"), "order_id": .string("wo_1"),
            "order_title": .string("Market numbers"), "agent": .string("Research Desk"), "ended_as": .string("failed"),
            "report": .string(""), "attempt_run_id": .string("run_reported"),
        ]
        chat.runs = [
            "run_lead": RunTimeline().adding(EventRecord(id: 30, runId: "run_lead", ts: 30, kind: "steer", data: report))!.adding(
                EventRecord(id: 40, runId: "run_lead", ts: 40, kind: "run_finished", data: ["status": .string("done"), "result": .string("Here is the post.")]))!,
            "run_failed": finished("run_failed", agent: "Scout", status: "failed", at: 20),
            "run_stopped": finished("run_stopped", agent: "Copy Editor", status: "cancelled", at: 21),
            "run_done": finished("run_done", agent: "Scout", status: "done", at: 22),
            "run_plain": finished("run_plain", agent: nil, status: "failed", at: 23),
            "run_reported": finished("run_reported", agent: "Research Desk", status: "failed", at: 24),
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
