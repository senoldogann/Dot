import Foundation
import XCTest

@testable import DotEngine

/// Hide instead of delete (item 2465): which chats and bots stand under Hidden, a hide on its way showing at once, and the
/// flag read from the Mac's list and agents, an older Mac's (with no flag) hiding nothing.
final class HidingTests: XCTestCase {
    private func row(_ id: String, hiddenAt: Double?, asks: Int, status: String) -> ThreadRow {
        ThreadRow(
            summary: ThreadSummary(
                id: id, title: id, source: "ui", createdAt: 1, updatedAt: 1, pinnedAt: nil, runCount: 1, latestRunId: "r-\(id)",
                latestStatus: status, latestCreatedAt: 1, unread: false, actorId: nil, lastMessage: "", lastRole: "assistant", hiddenAt: hiddenAt),
            revision: 1, asks: asks, helpers: 0, background: [])
    }

    private func record(_ id: String, hiddenAt: Double?) -> AgentRecord {
        var made: AgentRecord = AgentRecord(
            id: id, name: id, role: "", instructions: "", effort: nil, approvals: nil, tools: [], createdAt: 0, updatedAt: 0,
            look: nil, pausedAt: nil, refuses: nil)
        made.hiddenAt = hiddenAt
        return made
    }

    func testAHiddenChatStandsHiddenUnlessItWaitsOnTheOwner() {
        XCTAssertTrue(standsHidden(row("t1", hiddenAt: 5, asks: 0, status: "done"), pending: [:]))
        XCTAssertFalse(standsHidden(row("t2", hiddenAt: nil, asks: 0, status: "done"), pending: [:]))
        XCTAssertFalse(standsHidden(row("t3", hiddenAt: 5, asks: 1, status: "done"), pending: [:]), "an ask (a payment's too) stays in sight")
        XCTAssertFalse(standsHidden(row("t4", hiddenAt: 5, asks: 0, status: "blocked"), pending: [:]), "a run blocked on the owner stays in sight")
    }

    func testAHideOnItsWayShowsAtOnceAndARefusedOneDoesNot() {
        var refused: OutboxItem = OutboxItem(id: "o3", action: .hide(thread: "t3", hidden: true), createdAt: 3)
        refused.phase = .failed
        let outbox: [OutboxItem] = [
            OutboxItem(id: "o1", action: .hide(thread: "t1", hidden: true), createdAt: 1),
            OutboxItem(id: "o2", action: .hide(thread: "t2", hidden: false), createdAt: 2),
            OutboxItem(id: "o4", action: .pin(thread: "t1", pinned: true), createdAt: 4),
            refused,
        ]
        let pending: [String: Bool] = hidesUnderWay(outbox)
        XCTAssertEqual(pending, ["t1": true, "t2": false])
        XCTAssertTrue(standsHidden(row("t1", hiddenAt: nil, asks: 0, status: "done"), pending: pending))
        XCTAssertFalse(standsHidden(row("t2", hiddenAt: 5, asks: 0, status: "done"), pending: pending), "an Unhide on its way brings it back")
        XCTAssertFalse(standsHidden(row("t3", hiddenAt: nil, asks: 0, status: "done"), pending: pending))
    }

    func testAHiddenBotStandsHiddenUnlessItAsksAndDotNever() {
        let hidden: Bot = Bot(record: record("a1", hiddenAt: 5), chats: [], main: .unread, canStartFresh: true, unread: 2, asks: 0, load: nil)
        let asking: Bot = Bot(record: record("a2", hiddenAt: 5), chats: [], main: .unread, canStartFresh: true, unread: 0, asks: 1, load: nil)
        let dot: Bot = Bot(record: record(dotAgentId, hiddenAt: 5), chats: [], main: .unread, canStartFresh: true, unread: 0, asks: 0, load: nil)
        XCTAssertTrue(standsHidden(hidden))
        XCTAssertFalse(standsHidden(asking))
        XCTAssertFalse(standsHidden(dot))
        XCTAssertEqual(unreadBots([hidden], except: nil, muted: []), 1, "a hidden bot's unread chats still count")
    }

    private func group(_ id: String, hiddenAt: Double?, asks: Int = 0) -> GroupChat {
        let team: TeamSummary = TeamSummary(
            record: NamedRecord(id: id, name: id, role: nil, purpose: nil, hiddenAt: hiddenAt), members: nil, home: nil, main: .unread)
        return GroupChat(team: team, chats: [], main: .unread, unread: 0, asks: asks)
    }

    /// Item 2882: a group chat is hidden by its team's flag, as a bot is by the bot's, and the same stay-in-sight rule holds.
    func testAHiddenGroupChatStandsHiddenUnlessOneOfItsChatsWaitsOnTheOwner() {
        XCTAssertTrue(standsHidden(group("g1", hiddenAt: 5)))
        XCTAssertFalse(standsHidden(group("g2", hiddenAt: nil)))
        XCTAssertFalse(standsHidden(group("g3", hiddenAt: 5, asks: 1)), "a chat that waits on the owner keeps its group in sight")
        let home: Bot = Bot(record: record("a1", hiddenAt: 5), chats: [], main: .unread, canStartFresh: true, unread: 0, asks: 0, load: nil)
        XCTAssertTrue(standsHidden(home), "a bot's flag is the bot's own")
    }

    func testATeamsFlagIsReadFromTheMacKeptAndReadBackAndAnOlderMacHidesNothing() throws {
        let decoder: JSONDecoder = JSONDecoder()
        let older: String = #"{"record": {"id": "team-1", "name": "Desk", "purpose": ""}, "members": []}"#
        let flagged: String = #"{"record": {"id": "team-1", "name": "Desk", "purpose": "", "hidden_at": 12.5}, "members": []}"#
        XCTAssertNil(try decoder.decode(TeamSummary.self, from: Data(older.utf8)).record.hiddenAt)
        let hidden: TeamSummary = try decoder.decode(TeamSummary.self, from: Data(flagged.utf8))
        XCTAssertEqual(hidden.record.hiddenAt, 12.5)
        // Kept and read back (the phone's cache), it is as hidden as it was.
        XCTAssertEqual(try decoder.decode(TeamSummary.self, from: JSONEncoder().encode(hidden)).record.hiddenAt, 12.5)
    }

    func testTheFlagIsReadFromTheMacAndAnOlderMacHidesNothing() throws {
        let decoder: JSONDecoder = JSONDecoder()
        let summary: String =
            #"{"id":"t1","title":"T","source":"ui","created_at":1,"updated_at":1,"pinned_at":null,"run_count":1,"latest_run_id":"r","latest_status":"done","latest_created_at":1,"unread":false,"actor_id":null,"last_message":"","last_role":"assistant"}"#
        XCTAssertNil(try decoder.decode(ThreadSummary.self, from: Data(summary.utf8)).hiddenAt)
        let flagged: String = summary.replacingOccurrences(of: #""unread":false"#, with: #""unread":false,"hidden_at":17.5"#)
        XCTAssertEqual(try decoder.decode(ThreadSummary.self, from: Data(flagged.utf8)).hiddenAt, 17.5)
        let agent: String =
            #"{"id":"a1","name":"A","role":"","instructions":"","effort":null,"approvals":null,"tools":[],"created_at":0,"updated_at":0,"look":null,"paused_at":null,"refuses":"","hidden_at":9}"#
        XCTAssertEqual(try decoder.decode(AgentRecord.self, from: Data(agent.utf8)).hiddenAt, 9)
    }
}
