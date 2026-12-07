import Foundation
import XCTest

@testable import DotEngine

/// Item 2845 (issue 1958): a push, a link and a row of Activity open a run through one resolver, which prefers the chat at
/// the top of the run's delegations. This is its pure part; `AppModel.resolveRun` reads the runs from the Mac.
final class RunOpeningTests: XCTestCase {
    private func run(_ id: String, thread: String, parent: String? = nil, agent: String? = nil) -> RunRecord {
        var record: RunRecord = RunRecord(
            id: id, threadId: thread, goal: "g", mode: "task", model: "m", status: "done", createdAt: 1, finishedAt: 2, result: "", parentRunId: parent,
            source: "ui", effort: nil, inputTokens: nil, outputTokens: nil, approvals: nil, followsReaction: nil)
        record.agentId = agent
        return record
    }

    func testARootThreadIsTheChatAndNothingIsRead() {
        XCTAssertEqual(runTarget(rootThread: "thr_root", chain: []), RunTarget(thread: "thr_root", agent: nil))
        // Even with the run read, the named root wins.
        XCTAssertEqual(runTarget(rootThread: "thr_root", chain: [run("run_a", thread: "thr_own")])?.thread, "thr_root")
    }

    func testAHelpersRunOpensTheChatThatStartedIt() {
        // run_c was delegated by run_b, which run_a (the chat's own run, of the bot "scribe") delegated.
        let chain: [RunRecord] = [
            run("run_c", thread: "thr_c", parent: "run_b", agent: "helper"),
            run("run_b", thread: "thr_b", parent: "run_a", agent: "helper"),
            run("run_a", thread: "thr_chat", agent: "scribe"),
        ]
        XCTAssertEqual(runTarget(rootThread: nil, chain: chain), RunTarget(thread: "thr_chat", agent: "scribe"), "the top run's chat and bot")
    }

    func testARunNoRunStartedOpensItsOwnChatAsBefore() {
        XCTAssertEqual(runTarget(rootThread: nil, chain: [run("run_a", thread: "thr_1")]), RunTarget(thread: "thr_1", agent: nil), "Dot's own run: no bot")
    }

    func testAClimbThatStoppedShortOpensTheLastRunRead() {
        // The run above run_b could not be read (gone): its own chat is the best that is known.
        let chain: [RunRecord] = [run("run_c", thread: "thr_c", parent: "run_b"), run("run_b", thread: "thr_b", parent: "run_gone")]
        XCTAssertEqual(runTarget(rootThread: nil, chain: chain)?.thread, "thr_b")
    }

    func testNoRunAndNoRootIsNoChat() {
        XCTAssertNil(runTarget(rootThread: nil, chain: []))
    }

    func testAnOlderPayloadWithOnlyARunIdStillNamesTheRun() {
        // A push before this item carries "#/runs/<id>" alone, a link "dotnext://run/<id>": the run's id is all they name.
        XCTAssertEqual(PhoneRunLink.run(inRoute: "#/runs/run_abc123"), "run_abc123")
        XCTAssertEqual(PhoneRunLink.run(inURL: URL(string: "dotnext://run/run_abc123")!), "run_abc123")
        XCTAssertNil(PhoneRunLink.run(inRoute: "#/chat/thr_1"), "a route that names no run is not one")
    }
}
