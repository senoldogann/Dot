import Foundation
import XCTest

@testable import DotEngine

/// The group chats and the bots to start from (PLAN §27's "+"): a team the daemon takes, the answers a template's Use
/// sends, and the daemon's answers as the phone reads them.
final class TeamsTests: XCTestCase {
    func testATeamIsCheckedAsTheDaemonChecksIt() {
        XCTAssertEqual(
            TeamEdit.checked(name: "  Launch  ", purpose: " Ship it ", agents: ["a", "b", "a"]),
            TeamEdit(name: "Launch", purpose: "Ship it", agents: ["a", "b"]), "trimmed, each bot once, in order")
        XCTAssertNil(TeamEdit.checked(name: " ", purpose: "", agents: ["a"]), "a name is needed")
        XCTAssertNil(TeamEdit.checked(name: "Launch", purpose: "", agents: []), "a bot is needed")
        XCTAssertNil(TeamEdit.checked(name: String(repeating: "x", count: 61), purpose: "", agents: ["a"]), "60 characters at most")
        XCTAssertNil(TeamEdit.checked(name: "Launch", purpose: String(repeating: "x", count: 501), agents: ["a"]), "a purpose of 500 at most")
        XCTAssertNil(TeamEdit.checked(name: "Launch", purpose: "", agents: (0...50).map(String.init)), "50 bots at most")
    }

    func testATemplatesAnswersGoOnlyWhenOneWasGiven() {
        XCTAssertNil(templateAnswers(["", "  "]), "no body: the template's own instructions")
        XCTAssertNil(templateAnswers([]))
        XCTAssertEqual(templateAnswers([" Oulu ", ""]), ["Oulu", ""], "in order, an empty answer kept in its place")
    }

    func testTheDaemonsTemplatesAndTeamPageRead() throws {
        let templates: Data = Data(
            #"""
            [{"id":"inbox","name":"Inbox keeper","role":"Reads your mail","instructions":"…","tools":["apple_script"],
              "look":{"shape":"blob","expression":"calm","colour":"teal"},"needs":"Mail on this Mac",
              "schedule":"Every morning at 8","cron":"0 8 * * *","task":"Read the inbox","refuses":[],"questions":["Which account?"]}]
            """#.utf8)
        let read: [BotTemplate] = try JSONDecoder().decode([BotTemplate].self, from: templates)
        XCTAssertEqual(read.first?.questions, ["Which account?"])
        XCTAssertEqual(read.first?.cron, "0 8 * * *")

        let page: Data = Data(
            #"""
            {"record":{"id":"t1","name":"Launch","purpose":"Ship it","agents":["a1"],"created_at":1,"ready_team":null},
             "members":[{"id":"a1","name":"Scout","role":"Looks","instructions":"","model":"","effort":null,"approvals":null,
               "tools":[],"created_at":1,"updated_at":1,"look":null,"paused_at":null,"refuses":null}],
             "chats":[]}
            """#.utf8)
        let team: TeamDetail = try JSONDecoder().decode(TeamDetail.self, from: page)
        XCTAssertEqual(team.record.agents, ["a1"])
        XCTAssertEqual(team.members.first?.name, "Scout")
    }

    /// Item 2286: the gallery shows Dot's own first, then the catalogue by category in its order; a search keeps the
    /// templates whose name, role, category or source holds it, and leaves out a group with none.
    func testTheGalleryGroupsTheCatalogueAndASearchNarrowsIt() throws {
        let data: Data = Data(
            #"""
            [{"id":"copy-editor","name":"Copy Editor","role":"Rewrites a draft","instructions":"…","tools":["read_file"],
              "look":{"shape":"circle","expression":"happy","colour":"cream"},"needs":"","schedule":"","cron":"","task":"",
              "refuses":[],"questions":[]},
             {"id":"gbt-pr-reviewer","name":"PR Reviewer","role":"Risk-first pull request reviewer","instructions":"…",
              "tools":["read_file","web_fetch"],"look":{"shape":"circle","expression":"happy","colour":"ink"},
              "needs":"GitHub connected to Dot","schedule":"","cron":"","task":"","refuses":[],"questions":[],
              "category":"engineering","source":{"collection":"Grok Bot Templates","repo":"cobusgreyling/grok-bot-templates",
              "path":"templates/engineering/pr-reviewer/template.yaml","commit":"4f3f28b4e6578cd227ff7f4b78ec91d15fd091b5",
              "author":"Cobus Greyling","licence":"MIT","url":"https://github.com/x"}},
             {"id":"agb-daily-brief","name":"Daily Brief","role":"Morning briefing","instructions":"…","tools":["read_file"],
              "look":{"shape":"circle","expression":"happy","colour":"blue"},"needs":"","schedule":"","cron":"","task":"",
              "refuses":[],"questions":[],"category":"productivity","source":{"collection":"Awesome Grok Bot",
              "repo":"mergisi/awesome-grokbot","path":"bots/productivity/daily-brief/PROFILE.md",
              "commit":"6210f2034c5737d1be100e227c8d308d9757ecf4","author":"mergisi","licence":"CC0-1.0","url":"https://github.com/y"}}]
            """#.utf8)
        let read: [BotTemplate] = try JSONDecoder().decode([BotTemplate].self, from: data)
        XCTAssertNil(read[0].source, "one of Dot's own names no source")
        XCTAssertEqual(read[1].source?.licence, "MIT")
        let shelf: TemplateShelf = TemplateShelf(own: [read[0]], catalogue: [read[1], read[2]])
        let label: (String) -> String = { $0 == "engineering" ? "Yazılım" : $0 }
        let all: [TemplateGroup] = templateGroups(shelf, query: "", label: label, own: "Dot's own")
        XCTAssertEqual(all.map(\.category), [nil, "productivity", "engineering"], "Dot's own, then the catalogue's order")
        XCTAssertEqual(templateGroups(shelf, query: " yazılım ", label: label, own: "Dot's own").map(\.id), ["engineering"])
        XCTAssertEqual(templateGroups(shelf, query: "mergisi", label: label, own: "Dot's own").flatMap(\.templates).map(\.id), ["agb-daily-brief"])
        XCTAssertEqual(templateGroups(shelf, query: "dot's own", label: label, own: "Dot's own").map(\.id), [""])
        XCTAssertTrue(templateGroups(shelf, query: "nothing like it", label: label, own: "Dot's own").isEmpty)
    }
}
