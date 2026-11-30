import Foundation
import XCTest

@testable import DotEngine

/// The chats the switcher under a chat's header offers (item 2241).
final class ChatSwitcherTests: XCTestCase {
    private func row(_ id: String, status: String, asks: Int, created: Double) -> ThreadRow {
        ThreadRow(
            summary: ThreadSummary(
                id: id, title: "Chat \(id)", source: "phone", createdAt: created, updatedAt: 100 - created, pinnedAt: nil, runCount: 1,
                latestRunId: "r-\(id)", latestStatus: status, latestCreatedAt: created, unread: false, actorId: nil, lastMessage: "",
                lastRole: "assistant"),
            revision: 1, asks: asks, helpers: 0, background: nil)
    }

    private func helper(_ run: String, thread: String, agent: String?, status: String, started: Double, parent: String) -> HelperView {
        HelperView(
            runId: run, parentRunId: parent, threadId: thread, agentId: agent, title: "Part \(thread)", status: status, startedAt: started,
            finishedAt: nil, provider: "dot", model: "m", effort: nil, step: nil, blocking: true, stop: "/api/runs/\(run)/cancel")
    }

    func testABotOffersItsChatsAtWorkAndTheOpenOneNewestStartedFirst() {
        let rows: [ThreadRow] = [
            row("old", status: "done", asks: 0, created: 1),
            row("open", status: "done", asks: 0, created: 2),
            row("ask", status: "done", asks: 1, created: 3),
            row("work", status: "running", asks: 0, created: 4),
            row("failed", status: "failed", asks: 0, created: 5),
        ]
        let chats: [SwitchChat] = botSwitchChats(rows, open: "open")
        XCTAssertEqual(chats.map(\.id), ["work", "ask", "open"], "a chat at rest is left out, the open one stays; ordered by start, not by the last move")
        XCTAssertEqual(chats.map(\.mark), [.working, .needsYou, .done])
    }

    func testABotWithNothingElseAtWorkOffersNoSwitcher() {
        XCTAssertEqual(botSwitchChats([row("open", status: "running", asks: 0, created: 1), row("b", status: "done", asks: 0, created: 2)], open: "open"), [])
        XCTAssertEqual(botSwitchChats([], open: "open"), [])
    }

    func testTheHelpersOfTheNewestRunAreOfferedEachChatOnceInTheOrderTheyStarted() {
        let helpers: [HelperView] = [
            helper("h3", thread: "t-sales", agent: "sales", status: "blocked", started: 3, parent: "r2"),
            helper("h1", thread: "t-hunter", agent: "hunter", status: "done", started: 1, parent: "r2"),
            helper("h0", thread: "t-older", agent: nil, status: "running", started: 0, parent: "r1"),
            helper("h4", thread: "t-hunter", agent: "hunter", status: "running", started: 4, parent: "r2"),
        ]
        let chats: [SwitchChat] = helperSwitchChats(helpers, run: "r2")
        XCTAssertEqual(chats.map(\.id), ["t-hunter", "t-sales"], "an older run's helper is left out; a chat a second helper worked in is one chip")
        XCTAssertEqual(chats.map(\.mark), [.working, .needsYou], "a chat is marked as its newest helper stands")
        XCTAssertEqual(chats.map(\.agentId), ["hunter", "sales"])
        XCTAssertEqual(chats.map(\.title), ["Part t-hunter", "Part t-sales"].map(shortTitle), "the helper's short title, as its row says it")
    }

    func testOneHelperOrNoRunOffersNoSwitcher() {
        let one: [HelperView] = [helper("h1", thread: "t1", agent: nil, status: "running", started: 1, parent: "r1")]
        XCTAssertEqual(helperSwitchChats(one, run: "r1"), [])
        XCTAssertEqual(helperSwitchChats(one, run: nil), [])
    }
}
