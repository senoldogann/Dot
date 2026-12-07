import XCTest

/// A read-only Settings walk and one scripted chat against the throwaway daemon in e2e_settings.sh.
@MainActor
final class RealDaemonWalkUITests: XCTestCase {
    private func launch(scene: String) throws -> XCUIApplication {
        let environment: [String: String] = ProcessInfo.processInfo.environment
        guard let host = environment["DOTNEXT_E2E_HOST"], host == "http://127.0.0.1:18793",
            let key = environment["DOTNEXT_E2E_KEY"]
        else {
            throw XCTSkip("run by e2e_settings.sh against its throwaway localhost daemon")
        }
        let app: XCUIApplication = XCUIApplication()
        app.launchArguments = ["-DotNextScene", scene, "-DotNextHost", host, "-DotNextKey", key, "-AppleLanguages", "(en)", "-AppleLocale", "en_US"]
        app.launch()
        return app
    }

    private func open(_ app: XCUIApplication, _ row: String) {
        let button: XCUIElement = app.scrollViews.buttons.matching(NSPredicate(format: "identifier == %@ OR label == %@ OR label BEGINSWITH %@", row, row, row + ",")).firstMatch
        let middle: CGFloat = app.windows.firstMatch.frame.midY
        for _ in 0..<6 where button.exists && !button.isHittable && button.frame.midY < middle { app.swipeDown() }
        for _ in 0..<6 where !button.isHittable { app.swipeUp() }
        XCTAssertTrue(button.waitForExistence(timeout: 10), "row \(row)")
        button.tap()
    }

    func testSettingsPagesReadTheThrowawayMac() throws {
        let app: XCUIApplication = try launch(scene: "settings")
        XCTAssertTrue(app.navigationBars["Settings"].waitForExistence(timeout: 20), "the settings sheet")
        // This Mac stands under Access (item 2649).
        open(app, "settings.access")
        open(app, "Devices")
        XCTAssertTrue(app.staticTexts["Your Mac proved it holds this phone's key."].waitForExistence(timeout: 30))
        app.navigationBars.buttons.element(boundBy: 0).tap()
        app.navigationBars.buttons.element(boundBy: 0).tap()
        // Each row and the title of the page it opens; nested rows are separated by a comma.
        let pages: [(String, String)] = [
            ("settings.profile", "Profile"), ("Notifications", "Notifications"), ("General", "General"), ("Appearance", "Appearance"), ("Chat", "Chat"),
            ("Scheduled tasks", "Scheduled tasks"), ("settings.access,How Dot asks", "Rules"), ("settings.access,Memory", "Memory"),
            ("Health and version", "Health and version"), ("Usage", "Usage"),
        ]
        for (path, page) in pages {
            let rows: [String] = path.components(separatedBy: ",")
            for row in rows { open(app, row) }
            XCTAssertTrue(app.navigationBars[page].waitForExistence(timeout: 10), page)
            let loading: XCUIElement = app.staticTexts["Reading your Mac…"]
            let deadline: Date = Date().addingTimeInterval(20)
            while loading.exists && Date() < deadline { usleep(300_000) }
            XCTAssertFalse(loading.exists, "\(page) still reading")
            XCTAssertFalse(app.staticTexts["Your Mac could not be reached."].exists, "\(page) could not reach the Mac")
            XCTAssertFalse(app.staticTexts["Your Mac refused this phone's key. Pair again."].exists, "\(page): key refused")
            if page == "Profile" {
                XCTAssertTrue(app.textFields["Your name"].waitForExistence(timeout: 10))
            }
            let shot: XCTAttachment = XCTAttachment(screenshot: app.screenshot())
            shot.name = "real-\(page)"
            shot.lifetime = .keepAlways
            add(shot)
            for _ in rows { app.navigationBars.buttons.element(boundBy: 0).tap() }
        }
    }

    func testAShortTestChatIsAnswered() throws {
        let app: XCUIApplication = try launch(scene: "home")
        let dot: XCUIElement = app.buttons["home.bot.dot"]
        XCTAssertTrue(dot.waitForExistence(timeout: 20))
        dot.tap()
        let more: XCUIElement = app.buttons["More"]
        XCTAssertTrue(more.waitForExistence(timeout: 20))
        more.tap()
        // A bot has one chat (item 2609): Start fresh leaves it for an empty one.
        app.buttons["Start fresh"].tap()
        let field: XCUIElement = app.textFields["composer.field"].exists ? app.textFields["composer.field"] : app.textViews["composer.field"]
        XCTAssertTrue(field.waitForExistence(timeout: 10))
        field.tap()
        field.typeText("Test the local chat path")
        app.buttons["composer.send"].tap()
        // Dot's chat opens the new chat at once and it turns into the real chat in place (item 1849).
        let answer: XCUIElement = app.staticTexts.matching(NSPredicate(format: "label BEGINSWITH %@", "Echo: Test the local chat path")).firstMatch
        XCTAssertTrue(answer.waitForExistence(timeout: 30), "the local scripted model’s answer")
        let shot: XCTAttachment = XCTAttachment(screenshot: app.screenshot())
        shot.name = "real-chat"
        shot.lifetime = .keepAlways
        add(shot)
    }
}
