import XCTest

/// The owner's lines, the skills of other agents, the night's time, Snapshots, Speed and the licences on the phone
/// (items 2211-2214), on the debug build's Settings fixture.
final class ToolsSettingsUITests: XCTestCase {
    private func launch(_ scene: String) -> XCUIApplication {
        let app: XCUIApplication = XCUIApplication()
        app.launchArguments = ["-DotNextScene", scene, "-AppleLanguages", "(en)", "-AppleLocale", "en_US"]
        app.launch()
        return app
    }

    func testTheOwnersLinesStandInMemoryAndOneIsAdded() {
        let app: XCUIApplication = launch("settings-memory")
        XCTAssertTrue(app.staticTexts["Şenol runs a one-person firm in Oulu."].waitForExistence(timeout: 15), "Dot's line, read only")
        XCTAssertTrue(app.buttons.matching(identifier: "memory.ownerLine").firstMatch.exists, "the owner's own line")
        app.buttons["memory.addOwnerLine"].tap()
        // The form's own field: the page's search field stands on the page too.
        let field: XCUIElement = app.alerts.textFields.firstMatch
        XCTAssertTrue(field.waitForExistence(timeout: 5))
        field.typeText("I work from Oulu.")
        app.buttons["Save"].tap()
        XCTAssertEqual(XCTWaiter.wait(for: [XCTNSPredicateExpectation(predicate: NSPredicate(format: "count == 2"), object: app.buttons.matching(identifier: "memory.ownerLine"))], timeout: 5), .completed)
    }

    /// Item 2297: a note about the owner a task saved from a page asks whether it is right, and Right says so in one tap.
    func testANoteAboutYouSavedFromAPageIsSaidToBeRight() {
        let app: XCUIApplication = launch("settings-memory")
        let right: XCUIElement = app.buttons["memory.rightNote"]
        XCTAssertTrue(right.waitForExistence(timeout: 15), "the note saved from a page asks whether it is right")
        XCTAssertTrue(app.staticTexts["Saved from a page Dot read — is it right?"].exists)
        XCTAssertTrue(app.staticTexts["Şenol's company site runs on Vercel."].exists, "the fact, which asks nothing")
        right.tap()
        XCTAssertEqual(XCTWaiter.wait(for: [XCTNSPredicateExpectation(predicate: NSPredicate(format: "exists == false"), object: right)], timeout: 5), .completed)
        XCTAssertTrue(app.staticTexts["Tasks are handed this note again."].waitForExistence(timeout: 5))
    }

    func testASkillOfAnotherAgentIsAddedAndAServerIsLeftToTheMac() {
        let app: XCUIApplication = launch("settings-skills-elsewhere")
        let skill: XCUIElement = app.switches.matching(NSPredicate(format: "identifier == 'elsewhere.skill' AND label BEGINSWITH %@", "pdf-forms")).firstMatch
        XCTAssertTrue(skill.waitForExistence(timeout: 15))
        XCTAssertEqual(skill.value as? String, "0")
        skill.switches.firstMatch.tap()
        XCTAssertEqual(XCTWaiter.wait(for: [XCTNSPredicateExpectation(predicate: NSPredicate(format: "value == '1'"), object: skill)], timeout: 5), .completed)
        XCTAssertFalse(app.switches.matching(NSPredicate(format: "label BEGINSWITH %@", "linear")).firstMatch.exists, "a server is added on the Mac alone")
        XCTAssertTrue(app.staticTexts["linear"].exists)
    }

    func testSnapshotsSpeedAndLicencesOpen() {
        let snapshots: XCUIApplication = launch("settings-snapshots")
        XCTAssertTrue(snapshots.switches["snapshots.enabled"].waitForExistence(timeout: 15))
        XCTAssertTrue(snapshots.switches["snapshots.double_tap"].exists)
        snapshots.terminate()
        let speed: XCUIApplication = launch("settings-speed")
        XCTAssertTrue(speed.staticTexts["shell"].waitForExistence(timeout: 15))
        // Day by day (item 2305): a row a number, its words, today's value and its change since yesterday.
        speed.buttons["Day by day"].tap()
        let stopped: XCUIElement = speed.descendants(matching: .any)["speed.daily.stopped"]
        XCTAssertTrue(stopped.waitForExistence(timeout: 15))
        XCTAssertTrue(stopped.label.contains("Tasks you stopped"), stopped.label)
        XCTAssertTrue(stopped.label.contains("yesterday"), stopped.label)
        speed.terminate()
        let licences: XCUIApplication = launch("settings-licences")
        XCTAssertTrue(licences.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", "fastapi")).firstMatch.waitForExistence(timeout: 15))
    }

    func testTheNightsTimeStandsInModels() {
        let app: XCUIApplication = launch("settings-models")
        let night: XCUIElement = app.descendants(matching: .any)["models.nightTime"]
        XCTAssertTrue(app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", "Main model")).firstMatch.waitForExistence(timeout: 15))
        for _ in 0..<10 where !night.exists || !night.isHittable { app.swipeUp() }
        XCTAssertTrue(night.exists)
        XCTAssertTrue(night.label.contains("04:10") || (night.value as? String ?? "").contains("04:10"), "\(night.label) \(String(describing: night.value))")
    }
}
