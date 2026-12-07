import XCTest

/// The global settings the phone gained so that every setting of the Mac's is on both (items 2205-2207), on the debug
/// build's Settings fixture: the safety switches go on here and stand greyed once on (off is the Mac's), and Dot.app's
/// own settings stand in Maintenance.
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

    func testDotAppsOwnSettingsStandInMaintenance() {
        let app: XCUIApplication = launch("settings-maintenance")
        let login: XCUIElement = app.switches["desktopApp.login"]
        XCTAssertTrue(login.waitForExistence(timeout: 15))
        XCTAssertEqual(login.value as? String, "1")
        XCTAssertTrue(app.descendants(matching: .any)["desktopApp.language"].exists)
    }
}
