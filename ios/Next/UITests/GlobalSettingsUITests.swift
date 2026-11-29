import XCTest

/// The global settings the phone gained so that every setting of the Mac's is on both (items 2205-2207), on the debug
/// build's Settings fixture: the safety switches go on here and stand greyed once on (off is the Mac's), the chat size
/// of each model in use is chosen from its menu, and Dot.app's own settings stand in Maintenance.
final class GlobalSettingsUITests: XCTestCase {
    private func launch(_ scene: String) -> XCUIApplication {
        let app: XCUIApplication = XCUIApplication()
        app.launchArguments = ["-DotNextScene", scene, "-AppleLanguages", "(en)", "-AppleLocale", "en_US"]
        app.launch()
        return app
    }

    private func scrolledTo(_ element: XCUIElement, in app: XCUIApplication) -> XCUIElement {
        for _ in 0..<8 where !element.isHittable { app.swipeUp() }
        return element
    }

    func testASafetySwitchGoesOnHereAndThenStandsGreyed() {
        let app: XCUIApplication = launch("settings-rules")
        let sandbox: XCUIElement = app.switches["rules.sandbox"]
        XCTAssertTrue(sandbox.waitForExistence(timeout: 15))
        XCTAssertTrue(app.switches["rules.judge"].exists, "the extra checker stands beside it")
        _ = scrolledTo(sandbox, in: app)
        XCTAssertEqual(sandbox.value as? String, "0")
        XCTAssertTrue(sandbox.isEnabled, "off, it can be switched on from the phone")
        sandbox.switches.firstMatch.tap()
        let on: NSPredicate = NSPredicate(format: "value == '1' AND isEnabled == false")
        XCTAssertEqual(XCTWaiter.wait(for: [XCTNSPredicateExpectation(predicate: on, object: sandbox)], timeout: 5), .completed)
    }

    func testEachModelInUseHasItsChatSize() {
        let app: XCUIApplication = launch("settings-models")
        XCTAssertTrue(app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", "Main model")).firstMatch.waitForExistence(timeout: 15))
        let rows: XCUIElementQuery = app.descendants(matching: .any).matching(identifier: "models.context")
        let flash: XCUIElement = rows.matching(NSPredicate(format: "label BEGINSWITH %@", "DeepSeek V4.1 Flash")).firstMatch
        _ = scrolledTo(flash, in: app)
        XCTAssertTrue(flash.exists, "the fast model's chat size")
        XCTAssertTrue(flash.label.contains("96K"), flash.label)
        flash.tap()
        let larger: XCUIElement = app.buttons["128K"]
        XCTAssertTrue(larger.waitForExistence(timeout: 5), "the menu offers the sizes the Mac allows")
        larger.tap()
        XCTAssertEqual(XCTWaiter.wait(for: [XCTNSPredicateExpectation(predicate: NSPredicate(format: "label CONTAINS '128K'"), object: flash)], timeout: 5), .completed)
    }

    func testDotAppsOwnSettingsStandInMaintenance() {
        let app: XCUIApplication = launch("settings-maintenance")
        let login: XCUIElement = app.switches["desktopApp.login"]
        XCTAssertTrue(login.waitForExistence(timeout: 15))
        XCTAssertEqual(login.value as? String, "1")
        XCTAssertTrue(app.descendants(matching: .any)["desktopApp.language"].exists)
    }
}
