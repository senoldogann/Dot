import XCTest

@testable import DotEngine

/// The one helper row of the phone (owner 2026-11-28): the in-chat group, This chat › Helpers and the Agents sheet draw
/// the same facts, and This chat's Cost says a cost, not a duration.
final class HelperRowsTests: XCTestCase {
    private func helper(status: String, finishedAt: Double?, effort: String?, step: HelperStep?) -> HelperView {
        HelperView(
            runId: "run_h", parentRunId: "run_p", threadId: "thr_h", agentId: nil, agentName: nil,
            title: "Turkish Airlines'ın kendi sitesinden fiyatı oku. Sonra yaz.", status: status, startedAt: 100, finishedAt: finishedAt,
            provider: "opencode_go", model: "deepseek-v4.1-flash", effort: effort, step: step, blocking: true, stop: "/runs/run_h/cancel")
    }

    private func costs(_ cost: String) throws -> RunCosts {
        try JSONDecoder().decode(
            RunCosts.self,
            from: Data(
                """
                {"run_id":"run_a","status":"running","minutes":5.02,"tool_seconds":30,"waited_s":0,"tools":[],
                 "stats":{"model":"m","steps":7,"input_tokens":466304,"output_tokens":8142,"tool_calls":5,"tool_errors":0,
                          "time":{"timed_runs":1,"model_seconds":90,"step_seconds_median":3,"step_seconds_p90":9,"compaction_seconds":0,
                                  "side_call_seconds":0,"cached_tokens":0,"cached_share":null}},
                 "cost":\(cost)}
                """.utf8))
    }

    func testAWorkingHelperShowsItsTitleAndItsStepWithAClockThatRuns() {
        let step: HelperStep = HelperStep(tool: "browser_snapshot", target: "", line: "Browser snapshot", at: 120)
        let facts: HelperRowFacts = helperRowFacts(helper(status: "running", finishedAt: nil, effort: "high", step: step), stopsAsked: [])
        XCTAssertEqual(facts.phase, .working)
        XCTAssertEqual(facts.title, "Turkish Airlines'ın kendi sitesinden…", "the short title every row shows")
        XCTAssertEqual(facts.step, step)
        XCTAssertNil(facts.endedAt, "a live helper's clock runs")
        XCTAssertEqual(facts.thread, "thr_h")
    }

    /// Item 2760 (the owner's shots of 2026-12-07, a row read "Work order · Anthropic · claude-sonnet-5-5 · High"): a
    /// row names who works on it, by the name the daemon sent with the helper, and wears that bot's face; a plain helper
    /// has no name (the app says its role) and wears its run's face. The name stays through the helper's step and end.
    func testARowNamesTheBotAtWorkByTheDaemonsNameAndWearsItsFace() {
        let order: HelperView = HelperView(
            runId: "run_o", parentRunId: "run_p", threadId: "thr_o", agentId: "agent_artist", agentName: "Perplexity Asset Artist",
            title: "Work order: Draw the cover", status: "running", startedAt: 100, finishedAt: nil, provider: "anthropic",
            model: "claude-sonnet-5-5", effort: "high", step: nil, blocking: true, stop: "/runs/run_o/cancel")
        let facts: HelperRowFacts = helperRowFacts(order, stopsAsked: [])
        XCTAssertEqual(facts.name, "Perplexity Asset Artist")
        XCTAssertEqual(facts.actorId, "agent_artist")
        let later: HelperView = order.doing(HelperStep(tool: "shell", target: "ls", line: "Running a command", at: 130)).ended(status: "done", at: 160)
        XCTAssertEqual(helperRowFacts(later, stopsAsked: []).name, "Perplexity Asset Artist", "its step and its end keep its name")
        let plain: HelperRowFacts = helperRowFacts(helper(status: "running", finishedAt: nil, effort: nil, step: nil), stopsAsked: [])
        XCTAssertNil(plain.name, "no name is made up for a plain helper")
        XCTAssertEqual(plain.actorId, "run_h")
        let unnamed: HelperView = HelperView(
            runId: "run_u", parentRunId: "run_p", threadId: "thr_u", agentId: "agent_scout", agentName: "", title: "Count", status: "done",
            startedAt: 1, finishedAt: 2, provider: "p", model: "m", effort: nil, step: nil, blocking: false, stop: "")
        XCTAssertNil(helperWorkerName(unnamed), "an empty name is no name")
    }

    func testAStopTheOwnerPressedSaysStoppingUntilTheHelperEnded() {
        let live: HelperRowFacts = helperRowFacts(helper(status: "blocked", finishedAt: nil, effort: nil, step: nil), stopsAsked: ["run_h"])
        XCTAssertEqual(live.phase, .stopping)
        let ended: HelperRowFacts = helperRowFacts(helper(status: "cancelled", finishedAt: 160, effort: nil, step: nil), stopsAsked: ["run_h"])
        XCTAssertEqual(ended.phase, .stopped, "once it ended, its status says how")
        XCTAssertEqual(ended.endedAt, Date(timeIntervalSince1970: 160))
    }

    func testAnEndedHelperHasNoStep() {
        let step: HelperStep = HelperStep(tool: "read_file", target: "a.md", line: "Read a.md", at: 120)
        let facts: HelperRowFacts = helperRowFacts(helper(status: "done", finishedAt: nil, effort: "", step: step), stopsAsked: [])
        XCTAssertEqual(facts.phase, .done)
        XCTAssertNil(facts.step, "an ended helper is at no step")
        XCTAssertEqual(facts.endedAt, Date(timeIntervalSince1970: 100), "an end the daemon did not give stops the clock at the start")
    }

    func testEveryStatusHasItsPhase() {
        XCTAssertEqual(["queued", "running", "ending", "blocked", "failed", "cancelled", "done"].map(helperPhase),
                       [.working, .working, .working, .waitingOnYou, .failed, .stopped, .done])
        XCTAssertEqual(HelperPhase.allCases.filter(\.isLive), [.working, .waitingOnYou])
    }

    func testTheCostSaysDollarsAPlanOrUnknownAsTheWebDoesNeverADuration() throws {
        XCTAssertEqual(
            runCostLine(try costs(#"{"usd":0.4249,"priced_usd":0.4249,"unknown_models":[],"plan_models":[],"prices_at":1}"#)),
            .dollars(0.4249, plusPlan: false))
        XCTAssertEqual(
            runCostLine(try costs(#"{"usd":0.42,"priced_usd":0.42,"unknown_models":[],"plan_models":["claude_code:opus"],"prices_at":1}"#)),
            .dollars(0.42, plusPlan: true))
        XCTAssertEqual(runCostLine(try costs(#"{"usd":0,"priced_usd":0,"unknown_models":[],"plan_models":["claude_code:opus"],"prices_at":1}"#)), .onPlan)
        XCTAssertEqual(runCostLine(try costs(#"{"usd":null,"priced_usd":0.1,"unknown_models":["x:y"],"plan_models":[],"prices_at":1}"#)), .unknown)
        XCTAssertEqual(runCostLine(try costs(#"{"usd":null,"priced_usd":0,"unknown_models":["?"],"plan_models":[],"prices_at":null}"#)), .noPricesYet)
        XCTAssertEqual(runCostLine(try costs("null")), .tokens(474_446), "a daemon without prices: the tokens it counted")
    }

    func testDollarsReadAsTheWebWritesThem() {
        XCTAssertEqual(dollarWords(0), "$0")
        XCTAssertEqual(dollarWords(0.004), "<$0.01")
        XCTAssertEqual(dollarWords(0.4249), "$0.42")
        XCTAssertEqual(dollarWords(12.3), "$12.30")
    }
}
