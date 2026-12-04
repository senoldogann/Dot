import Foundation
import XCTest

@testable import DotEngine

/// One chat per bot (items 2608 and 2609): a bot opens on its main chat as the Mac's agents name it, on an empty chat when
/// it has none (Start fresh, or before its first chat), and, before the agents are read, on its latest conversation as
/// before; the list's `main_of` is optional, so a list from an older Mac decodes with none.
final class MainChatTests: XCTestCase {
    private func summary(_ id: String, updatedAt: Double, mainOf: String?) -> ThreadSummary {
        ThreadSummary(
            id: id, title: id, source: "ui", createdAt: 1, updatedAt: updatedAt, pinnedAt: nil, runCount: 1, latestRunId: "r-\(id)",
            latestStatus: "done", latestCreatedAt: 1, unread: false, actorId: nil, lastMessage: "", lastRole: "assistant", mainOf: mainOf)
    }

    private func row(_ id: String, updatedAt: Double) -> ThreadRow {
        ThreadRow(summary: summary(id, updatedAt: updatedAt, mainOf: nil), revision: 1, asks: 0, helpers: 0, background: [])
    }

    private let dot: AgentRecord = AgentRecord(
        id: dotAgentId, name: "Dot", role: "", instructions: "", model: "", effort: nil, approvals: nil, tools: [], createdAt: 0, updatedAt: 0,
        look: nil, pausedAt: nil, refuses: nil)

    private func dotBot(_ agents: [AgentSummary], gone: Set<String>) -> Bot {
        let rows: [ThreadRow] = [row("older", updatedAt: 1), row("newer", updatedAt: 2)]
        return bots(agents: agents, rows: rows, pinned: [], fallbackDot: dot, gone: gone, teams: [])[0]
    }

    func testABotOpensOnItsMainChatNotOnTheNewerOne() {
        let bot: Bot = dotBot([AgentSummary(record: dot, home: summary("older", updatedAt: 1, mainOf: dotAgentId), load: nil)], gone: [])
        XCTAssertEqual(bot.main, .chat("older"))
        XCTAssertEqual(bot.opens?.summary.id, "older", "the main chat, though a newer chat moved last")
        XCTAssertEqual(bot.latest?.summary.id, "newer")
    }

    func testABotWithNoMainChatOpensOnAnEmptyChat() {
        let fresh: Bot = dotBot([AgentSummary(record: dot, home: nil, load: nil)], gone: [])
        XCTAssertEqual(fresh.main, .none)
        XCTAssertNil(fresh.opens, "after Start fresh the bot opens on an empty chat")
        XCTAssertEqual(fresh.chats.map(\.summary.id), ["newer", "older"], "and its chats stay")
        let deleted: Bot = dotBot([AgentSummary(record: dot, home: summary("older", updatedAt: 1, mainOf: dotAgentId), load: nil)], gone: ["older"])
        XCTAssertEqual(deleted.main, .none, "a main chat deleted here is none")
    }

    func testBeforeTheAgentsAreReadABotOpensOnItsLatestConversation() {
        let unread: Bot = dotBot([], gone: [])
        XCTAssertEqual(unread.main, .unread)
        XCTAssertEqual(unread.opens?.summary.id, "newer")
    }

    func testAListOfAnOlderMacDecodesWithNoMainChatAndANewerOneSaysWhose() throws {
        let older: String = """
            {"id": "t1", "title": "Plan", "source": "ui", "created_at": 1, "updated_at": 2, "pinned_at": null, "run_count": 1,
             "latest_run_id": "r1", "latest_status": "done", "latest_created_at": 1, "unread": false, "actor_id": null,
             "last_message": "Done.", "last_role": "assistant"}
            """
        XCTAssertNil(try JSONDecoder().decode(ThreadSummary.self, from: Data(older.utf8)).mainOf)
        let newer: String = older.replacingOccurrences(of: "\"last_role\": \"assistant\"", with: "\"last_role\": \"assistant\", \"main_of\": \"dot\"")
        XCTAssertEqual(try JSONDecoder().decode(ThreadSummary.self, from: Data(newer.utf8)).mainOf, dotAgentId)
    }
}
