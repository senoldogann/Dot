import XCTest

@testable import DotEngine

/// The composer's pickers (PLAN §22): the trigger at the start of a word, the sections in their order and filtered as
/// the owner types, the picks a message carries, the commands the composer does itself.
final class PickerTests: XCTestCase {
    private let catalog: ComposerCatalog = ComposerCatalog(
        skills: [PickerItem(kind: .skill, token: "/pdf", name: "pdf", detail: "Read and make PDFs")],
        agents: [PickerItem(kind: .agent, token: "@Researcher", name: "Researcher", detail: "Finds sources")],
        teams: [PickerItem(kind: .team, token: "@Launch", name: "Launch", detail: "")],
        chats: [PickerItem(kind: .chat, token: "@\"Dentist\"", name: "Dentist", detail: "")],
        accounts: [PickerItem(kind: .account, token: "@me@example.com", name: "me@example.com", detail: "Google · mail")],
        files: [PickerItem(kind: .file, token: "#~/site/ci.yml", name: "~/site/ci.yml", detail: "+3 −1")])
    private let commands: [PickerItem] = [
        PickerItem(kind: .command, token: "/btw", name: "/btw", detail: ""), PickerItem(kind: .command, token: "/loop", name: "/loop", detail: ""),
    ]

    func testATriggerOpensAtTheStartOfAWordOnly() {
        XCTAssertEqual(pickerTrigger(in: "/"), .slash(""))
        XCTAssertEqual(pickerTrigger(in: "look at #ci"), .hash("ci"))
        XCTAssertEqual(pickerTrigger(in: "ask\n@res"), .at("res"))
        XCTAssertNil(pickerTrigger(in: "me@example"), "an address is no mention")
        XCTAssertNil(pickerTrigger(in: "done "), "a finished word closes the panel")
    }

    func testSectionsComeInTheirOrderAndFilterAsTheOwnerTypes() {
        XCTAssertEqual(pickerSections(.slash(""), commands: commands, catalog: catalog, limit: 5).map(\.kind), [.command, .skill])
        XCTAssertEqual(pickerSections(.at(""), commands: commands, catalog: catalog, limit: 5).map(\.kind), [.agent, .team, .chat, .account])
        XCTAssertEqual(pickerSections(.slash("lo"), commands: commands, catalog: catalog, limit: 5).flatMap(\.items).map(\.token), ["/loop"])
        XCTAssertEqual(pickerSections(.hash("ci"), commands: commands, catalog: catalog, limit: 5).flatMap(\.items).map(\.name), ["~/site/ci.yml"])
        XCTAssertEqual(pickerSections(.slash(""), commands: commands, catalog: catalog, limit: 1).first?.items.count, 1)
    }

    func testAMessageCarriesItsPicksAndLeavesTheirTokens() {
        let (text, picks): (String, MessagePicks) = messagePicks("/plan summarise /pdf the report for @me@example.com", catalog: catalog)
        XCTAssertEqual(text, "summarise the report for")
        XCTAssertEqual(picks, MessagePicks(skills: ["pdf"], accounts: ["me@example.com"], planFirst: true, once: nil))
        XCTAssertEqual(messagePicks("@Researcher look", catalog: catalog).text, "@Researcher look", "a mention of an agent stays in the words")
        // A token the panel put at the start of a line is a pick too, and the line break after it goes with it.
        let (lines, linePicks): (String, MessagePicks) = messagePicks("/plan\n/pdf\nread this\nand that", catalog: catalog)
        XCTAssertEqual(lines, "read this\nand that")
        XCTAssertEqual(linePicks, MessagePicks(skills: ["pdf"], accounts: [], planFirst: true, once: nil))
    }

    /// The owner's ask of 2026-12-07 (item 2755): `@` lists every chat by its title, not one row per bot: a bot's two
    /// chats (one a task of the other) and a group's chat, newest first, each saying whose it is; this chat is not
    /// offered; typing narrows them by title, and an older chat past the limit is reached by its words.
    func testAtListsEveryChatByItsTitleWithWhoseItIs() {
        let chats: [MentionChat] = [
            MentionChat(id: "thr_here", title: "Where we stand", latestAt: 50, agentId: "dot", teamId: nil),
            MentionChat(id: "thr_team", title: "Expedition kickoff", latestAt: 40, agentId: "dot", teamId: "team_1"),
            MentionChat(id: "thr_task", title: "Porto hotels", latestAt: 30, agentId: "agt_1", teamId: nil),
            MentionChat(id: "thr_main", title: "Lisbon flights", latestAt: 20, agentId: "agt_1", teamId: nil),
            MentionChat(id: "thr_dot", title: "Taxes", latestAt: 10, agentId: "dot", teamId: nil),
            MentionChat(id: "thr_gone", title: "Old plans", latestAt: 5, agentId: "agt_gone", teamId: nil),
        ]
        let items: [PickerItem] = chatPickerItems(
            chats, bots: ["dot": "Dot", "agt_1": "Trip Planner"], groups: ["team_1": "Expedition"], current: "thr_here", when: { "at \(Int($0))" })
        XCTAssertEqual(items.map(\.name), ["Expedition kickoff", "Porto hotels", "Lisbon flights", "Taxes", "Old plans"])
        XCTAssertEqual(items.map(\.detail), ["Expedition · at 40", "Trip Planner · at 30", "Trip Planner · at 20", "Dot · at 10", "at 5"])
        XCTAssertEqual(items.map(\.owner), [.group(id: "team_1"), .bot(id: "agt_1"), .bot(id: "agt_1"), .bot(id: "dot"), .bot(id: "agt_gone")])
        XCTAssertEqual(items[1].token, "@\"Porto hotels\"")
        let every: ComposerCatalog = ComposerCatalog(skills: [], agents: [], teams: [], chats: items, accounts: [], files: [])
        XCTAssertEqual(pickerSections(.at(""), commands: [], catalog: every, limit: 3).flatMap(\.items).map(\.name), ["Expedition kickoff", "Porto hotels", "Lisbon flights"])
        XCTAssertEqual(pickerSections(.at("porto"), commands: [], catalog: every, limit: 3).flatMap(\.items).map(\.name), ["Porto hotels"])
        XCTAssertEqual(pickerSections(.at("old"), commands: [], catalog: every, limit: 3).flatMap(\.items).map(\.name), ["Old plans"])
    }

    /// A plugin's skill is named with its plugin (`superpowers:brainstorming`): the `/` panel finds it as the owner types
    /// its plugin or its name, and it is picked as a skill of Dot's own is (item 2431).
    func testAPluginsSkillIsOfferedAndPickedAsAnyOther() {
        let plugin: ComposerCatalog = ComposerCatalog(
            skills: [PickerItem(kind: .skill, token: "/superpowers:brainstorming", name: "superpowers:brainstorming", detail: "Explore an idea")],
            agents: [], teams: [], chats: [], accounts: [], files: [])
        XCTAssertEqual(pickerSections(.slash("brain"), commands: commands, catalog: plugin, limit: 5).flatMap(\.items).map(\.name), ["superpowers:brainstorming"])
        XCTAssertEqual(pickerSections(.slash("superp"), commands: commands, catalog: plugin, limit: 5).flatMap(\.items).count, 1)
        let (text, picks): (String, MessagePicks) = messagePicks("/superpowers:brainstorming a name for the shop", catalog: plugin)
        XCTAssertEqual(text, "a name for the shop")
        XCTAssertEqual(picks.skills, ["superpowers:brainstorming"])
    }

    func testCommandRowsComeFromTheRecognizedWords() {
        let tokens = ComposerWord.allCases.map(\.token)
        XCTAssertEqual(tokens, ["/btw", "/side", "/loop", "/plan", "/model", "/stop"])
        XCTAssertEqual(composerCommand(ComposerWord.btw.token + " why"), .aside("why"))
        XCTAssertEqual(composerCommand(ComposerWord.side.token + " why"), .aside("why"))
        XCTAssertEqual(composerCommand(ComposerWord.loop.token + " 30m check"), .loop(every: "30m", text: "check"))
        XCTAssertTrue(messagePicks(ComposerWord.plan.token + " review", catalog: catalog).picks.planFirst)
        XCTAssertEqual(composerCommand(ComposerWord.model.token), .model)
        XCTAssertEqual(composerCommand(ComposerWord.stop.token), .stop)
    }

    func testCompletingAMentionOnlyChangesTheWordAfterANewline() {
        XCTAssertEqual(pickerTrigger(in: "keep me\n@Res"), .at("Res"))
        XCTAssertEqual(completing("keep me\n@Res", with: "@Researcher"), "keep me\n@Researcher ")
        XCTAssertEqual(completing("keep me @Res", with: "@Researcher"), "keep me @Researcher ")
    }

    func testCommandsTheComposerDoesItself() {
        XCTAssertEqual(composerCommand("/btw is it slow?"), .aside("is it slow?"))
        XCTAssertEqual(composerCommand("/side why"), .aside("why"))
        XCTAssertEqual(composerCommand("/loop 30m check the build"), .loop(every: "30m", text: "check the build"))
        XCTAssertEqual(composerCommand("/loop soon"), .loopHow)
        XCTAssertEqual(composerCommand("/stop"), .stop)
        XCTAssertEqual(composerCommand("/model"), .model)
        XCTAssertEqual(composerCommand("/btwx hi"), .message)
        XCTAssertEqual(composerCommand("plain words"), .message)
    }
}
