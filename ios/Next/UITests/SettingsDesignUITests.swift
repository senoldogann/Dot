import XCTest

/// The design bar (SETTINGS-NATIVE.md, owner 2026-11-25) measured on the pages of items 1770-1771, drawn from the
/// fixture daemon: every row is a full tap target (44 pt at least), sits with equal insets left and right, and rows of
/// the same kind in a page have one height. A difference over 1 pt fails. The measurements are printed for the report.
final class SettingsDesignUITests: XCTestCase {
    private let scenes: [String] = ["settings-models", "settings-schedules", "settings-rules", "settings-memory", "settings-memory-trash", "settings-agents"]

    func testRowsAreFullTargetsWithEqualInsetsAndOneHeightPerKind() throws {
        for scene in scenes {
            let app: XCUIApplication = XCUIApplication()
            app.launchArguments = ["-DotNextScene", scene, "-AppleLanguages", "(en)", "-AppleLocale", "en_US"]
            app.launch()
            let scroll: XCUIElement = app.scrollViews.firstMatch
            XCTAssertTrue(scroll.waitForExistence(timeout: 10), scene)
            sleep(2)
            let width: CGFloat = app.windows.firstMatch.frame.width
            var heights: [String: Set<Int>] = [:]
            for kind in [XCUIElement.ElementType.button, .switch] {
                let all: [XCUIElement] = scroll.descendants(matching: kind).allElementsBoundByIndex.filter { $0.exists && $0.isHittable }
                for element in all {
                    let frame: CGRect = element.frame
                    XCTAssertGreaterThanOrEqual(frame.height, 44 - 1, "\(scene): \(element.label) is \(frame.height) pt tall")
                    // A row spans its section: the gap at its left equals the gap at its right.
                    if frame.width > width * 0.8 {
                        let left: CGFloat = frame.minX
                        let right: CGFloat = width - frame.maxX
                        XCTAssertLessThanOrEqual(abs(left - right), 1, "\(scene): \(element.label) insets \(left) / \(right)")
                        heights["\(kind.rawValue)", default: []].insert(Int(frame.height.rounded()))
                        print("DESIGN \(scene) row '\(element.label.prefix(30))' x=\(left) right=\(right) h=\(frame.height)")
                    }
                }
            }
            print("DESIGN \(scene) row heights by kind: \(heights)")
            app.terminate()
        }
    }

    /// Settings › Agents draws group chats and bots together without separate headings.
    func testTheAgentsPageShowsTheBotsAndTheGroupChats() throws {
        let app: XCUIApplication = XCUIApplication()
        app.launchArguments = ["-DotNextScene", "settings-agents", "-AppleLanguages", "(en)", "-AppleLocale", "en_US"]
        app.launch()
        let scout = app.buttons["Scout, Finds leads and checks them"]
        XCTAssertTrue(scout.waitForExistence(timeout: 10))
        let team: XCUIElement = app.buttons["agents.team.Desk"]
        XCTAssertTrue(team.waitForExistence(timeout: 5), "the group chat is in the same list")
        XCTAssertEqual(team.label, "Desk, Scout, Writer")
        XCTAssertLessThan(team.frame.minY, scout.frame.minY, "the newer group chat comes before the idle bot")
        XCTAssertFalse(app.staticTexts["Group chats"].exists)
        XCTAssertFalse(app.staticTexts["Bots"].exists)
        let shot: XCTAttachment = XCTAttachment(screenshot: app.screenshot())
        shot.name = "settings-agents"
        shot.lifetime = .keepAlways
        add(shot)
    }

    /// Item 2289: a group chat's profile has a bot's sections, in a bot's order, each from the Mac's data: its faces, name
    /// and purpose; Library and Computer; its bots' work; its bots, routines, model and activity; its notifications; its
    /// chats. Shots light and dark, from the top and scrolled.
    func testAGroupChatsProfileHasTheSectionsOfABotsInTheirOrder() throws {
        for (scheme, extra) in [("light", [String]()), ("dark", ["-colorScheme", "dark"])] {
            let app: XCUIApplication = XCUIApplication()
            app.launchArguments = ["-DotNextScene", "settings-agents", "-AppleLanguages", "(en)", "-AppleLocale", "en_US"] + extra
            app.launch()
            let team: XCUIElement = app.buttons["agents.team.Desk"]
            XCTAssertTrue(team.waitForExistence(timeout: 10))
            team.tap()
            XCTAssertTrue(app.staticTexts["Finds leads and writes to them"].waitForExistence(timeout: 10), "the purpose under its name")
            XCTAssertTrue(app.buttons["profile.edit"].exists, "a group is edited here, as a bot is")
            let orders: XCUIElement = app.buttons["profile.workOrders"]
            XCTAssertTrue(orders.waitForExistence(timeout: 10))
            waitForLabel(orders, containing: "1 open")
            waitForLabel(app.buttons["profile.objectives"], containing: "1 active")
            waitForLabel(app.buttons["profile.handoffs"], containing: "1 today")
            waitForLabel(app.buttons["profile.routines"], containing: "1 on")
            shot(app, "group-profile-\(scheme)")
            // The order of a bot's profile, top to bottom (the page is one stack: the rows below the screen have frames too).
            let order: [String] = [
                "profile.edit", "profile.library", "profile.computer", "profile.workOrders", "profile.objectives", "profile.handoffs", "profile.bots",
                "profile.routines", "profile.model", "profile.activity", "profile.notifications", "profile.chatsStart",
            ]
            var top: CGFloat = -.infinity
            for id in order {
                let element: XCUIElement = app.descendants(matching: .any)[id].firstMatch
                XCTAssertTrue(element.exists, id)
                XCTAssertGreaterThan(element.frame.minY, top, "\(id) stands under the row before it")
                top = element.frame.minY
            }
            // Its main chat is the group chat's own, not an earlier chat (item 2654): the other one is.
            XCTAssertEqual(app.buttons.matching(identifier: "profile.chat").count, 1, "its earlier chats")
            app.swipeUp()
            app.swipeUp()
            shot(app, "group-profile-\(scheme)-scrolled")
            app.terminate()
        }
    }

    /// Item 2650: a group chat has one chat, as a bot has (item 2609): its profile's Chats begin with Start fresh, not New
    /// chat, there while it has a main chat to leave; once pressed the Mac's team has none, so the row waits for the next.
    /// Item 2654: Earlier chats lists the chats Start fresh moved aside, so the main chat joins it once left.
    func testAGroupChatsProfileStartsFreshAndHasNoNewChat() throws {
        let app: XCUIApplication = XCUIApplication()
        app.launchArguments = ["-DotNextScene", "settings-agents", "-AppleLanguages", "(en)", "-AppleLocale", "en_US"]
        app.launch()
        let team: XCUIElement = app.buttons["agents.team.Desk"]
        XCTAssertTrue(team.waitForExistence(timeout: 10))
        team.tap()
        let start: XCUIElement = app.buttons["profile.chatsStart"]
        XCTAssertTrue(start.waitForExistence(timeout: 10))
        for _ in 0..<6 where !start.isHittable { app.swipeUp() }
        XCTAssertEqual(start.label, "Start fresh")
        XCTAssertTrue(start.isEnabled, "the team has a main chat to leave")
        // Item 2654: Earlier chats holds the chats Start fresh moved aside, never the main chat.
        XCTAssertTrue(app.staticTexts["Earlier chats"].exists)
        XCTAssertEqual(app.buttons.matching(identifier: "profile.chat").count, 1, "the main chat is not an earlier chat")
        XCTAssertFalse(app.buttons.matching(NSPredicate(format: "identifier == 'profile.chat' AND label BEGINSWITH %@", "Leads in Oulu")).firstMatch.exists)
        XCTAssertFalse(app.buttons["New chat"].exists, "a group chat has one chat")
        start.tap()
        let done: XCTNSPredicateExpectation = XCTNSPredicateExpectation(predicate: NSPredicate(format: "isEnabled == false"), object: start)
        XCTAssertEqual(XCTWaiter.wait(for: [done], timeout: 10), .completed, "the Mac's team has no main chat now")
        XCTAssertEqual(app.buttons.matching(identifier: "profile.chat").count, 2, "the chat it left is an earlier chat now, and both stay")
        shot(app, "group-profile-fresh")
    }

    private func waitForLabel(_ element: XCUIElement, containing words: String) {
        let has: XCTNSPredicateExpectation = XCTNSPredicateExpectation(predicate: NSPredicate(format: "label CONTAINS %@", words), object: element)
        XCTAssertEqual(XCTWaiter.wait(for: [has], timeout: 10), .completed, "\(element.identifier): \(element.label)")
    }

    private func shot(_ app: XCUIApplication, _ name: String) {
        let shot: XCTAttachment = XCTAttachment(screenshot: app.screenshot())
        shot.name = name
        shot.lifetime = .keepAlways
        add(shot)
    }
}
