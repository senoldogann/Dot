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
}
