import Foundation
import XCTest

@testable import DotEngine

/// What the owner's bots answered stands in the chat that handed them their parts (item 2250, the web's item 668).
final class AgentSaidTests: XCTestCase {
    private func helper(_ run: String, agent: String?) -> HelperView {
        HelperView(
            runId: run, parentRunId: "run_lead", threadId: "thr_\(run)", agentId: agent, title: "Part", status: "done", startedAt: 1,
            finishedAt: 5, provider: "dot", model: "m", effort: nil, step: nil, blocking: true, stop: "/api/runs/\(run)/cancel")
    }

    private func ended(_ run: String, id: Int, at: Double, result: String, status: String) -> RunTimeline {
        RunTimeline().adding(EventRecord(id: id, runId: run, ts: at, kind: "run_finished", data: ["status": .string(status), "result": .string(result)]))!
    }

    func testABotsFinalWordsStandAtTheTimeItsRunEndedAndADotHelperSaysNothing() {
        let runs: [String: RunTimeline] = [
            "run_scout": ended("run_scout", id: 10, at: 20, result: "Found 8 posts.\n\n---\nGoal check: fine", status: "done"),
            "run_plain": ended("run_plain", id: 11, at: 21, result: "A plain helper's report.", status: "done"),
            // A stop's words are not the bot's message, as on the web (the pre-push review).
            "run_stopped": ended("run_stopped", id: 12, at: 22, result: "The run was stopped.", status: "cancelled"),
        ]
        let said: [Built] = agentSaidRows(
            [helper("run_scout", agent: "agt_scout"), helper("run_plain", agent: nil), helper("run_open", agent: "agt_x"), helper("run_stopped", agent: "agt_y")],
            runs: runs)
        XCTAssertEqual(said.map(\.item), [.agentSaid(id: "as:run_scout", agentId: "agt_scout", runId: "run_scout", text: "Found 8 posts.")])
        let rows: [Built] = [
            Built(item: .owner(id: "u:run_lead", text: "Go", delivery: nil, files: []), category: .owner, start: 1, end: 1),
            Built(item: .answer(id: "r:run_lead", text: "Done", writing: false, endedAt: nil), category: .answer(final: true), start: 30, end: 30),
        ]
        XCTAssertEqual(withAgentsSaid(rows, said: said).map(\.item.id), ["u:run_lead", "as:run_scout", "r:run_lead"], "before the lead's words on it")
    }

    /// A work order's attempt that came back (item 2588, the owner's shot of 2026-12-04: lead `run_mx82ywtv_46b9b3`,
    /// attempt `run_mx8306yr_b1241c`, order `wo_mx8306yp_3f48ad`): the report stands for the attempt's end, and the bot's
    /// "Message from" row of that run is not drawn under it. A bot's answer to an ordinary part keeps its row, and so does
    /// an attempt whose report was written before it named its run.
    func testAWorkOrdersAttemptIsToldByItsReportAloneAndAnOrdinaryPartKeepsItsMessage() {
        let lead: RunRecord = RunRecord(
            id: "run_lead", threadId: "thr_1", goal: "Make barge-in cough-proof", mode: "task", model: "m", status: "running", createdAt: 1,
            finishedAt: nil, result: "", parentRunId: nil, source: "ui", effort: nil, inputTokens: nil, outputTokens: nil, approvals: nil,
            followsReaction: nil)
        func chat(_ fields: [String: JSONValue]) -> ChatProjection {
            var chat: ChatProjection = ChatProjection(threadId: "thr_1")
            chat.view = ThreadView(
                revision: 1, thread: ThreadRecord(id: "thr_1", title: "Voice", source: "ui", createdAt: 1, updatedAt: 1, agentId: nil),
                summary: nil, runs: [lead], older: false, newest: nil, newestEvents: [], newestEventsCut: false,
                queue: QueueView(held: false, messages: [], besideRunId: nil, besideThreadId: nil), asks: [],
                helpers: [helper("run_attempt", agent: "agt_voice"), helper("run_part", agent: "agt_scout")], background: [], reactions: [],
                drafts: [], shownEvents: nil)
            let report: [String: JSONValue] = [
                "text": .string("[Note from Dot: work order wo_1 ...]"), "files": .array([]), "vouches": .bool(false), "tainted": .bool(true),
                "reaction": .string("note"), "of_dot": .bool(true), "source": .string("work_report"), "order_id": .string("wo_1"),
                "order_title": .string("Cough-proof barge-in"), "agent": .string("Voice Agent Expert"), "ended_as": .string("done"),
                "report": .string("Fix the two bugs first."),
            ]
            chat.runs = [
                "run_lead": RunTimeline().adding(
                    EventRecord(id: 30, runId: "run_lead", ts: 30, kind: "steer", data: report.merging(fields) { _, new in new }))!,
                "run_attempt": ended("run_attempt", id: 20, at: 20, result: "Fix the two bugs first.", status: "done"),
                "run_part": ended("run_part", id: 21, at: 21, result: "Found 8 posts.", status: "done"),
            ]
            chat.freshness = .live
            return chat
        }
        let said: (ChatProjection) -> [String] = { chat in
            conversation(of: chat, pending: [], streaming: true, context: .none).compactMap {
                if case .agentSaid(_, _, let run, _) = $0 { run } else { nil }
            }
        }
        let named: ChatProjection = chat(["attempt_run_id": .string("run_attempt")])
        XCTAssertEqual(said(named), ["run_part"])
        XCTAssertTrue(conversation(of: named, pending: [], streaming: true, context: .none).contains { if case .workReport = $0 { true } else { false } })
        XCTAssertFalse(
            transcript(of: named, pending: [], mode: .showAll, streaming: true, context: .none).contains { $0.id == "as:run_attempt" },
            "with the steps shown too")
        // The lead had ended and a newer run of the chat read the note (`_note_live`'s chat run): the report still stands
        // for the attempt.
        var later: ChatProjection = named
        later.runs["run_later"] = RunTimeline().adding(
            EventRecord(id: 30, runId: "run_later", ts: 30, kind: "steer", data: later.runs["run_lead"]!.events[0].data))!
        later.runs["run_lead"] = RunTimeline()
        XCTAssertEqual(said(later), ["run_part"])
        // Written before the field, or a stuck order's report (`null`): the bot's row stays.
        XCTAssertEqual(said(chat([:])), ["run_attempt", "run_part"])
        XCTAssertEqual(said(chat(["attempt_run_id": .null])), ["run_attempt", "run_part"])
    }
}
