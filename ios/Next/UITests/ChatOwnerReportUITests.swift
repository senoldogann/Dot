import XCTest

/// The owner's report of 2026-11-28 on the fixtures, in `ChatUITests` so the chat part of the `ios` workflow runs them.
extension ChatUITests {
    @MainActor
    private func launchScene(_ scene: String) -> XCUIApplication {
        let app: XCUIApplication = XCUIApplication()
        app.launchArguments = ["-DotNextScene", scene, "-AppleLanguages", "(en)", "-AppleLocale", "en_US"]
        app.launch()
        return app
    }

    /// A queued message the Mac says may run on its own offers Run separately under its words; one that may not offers
    /// none (item 2131).
    @MainActor
    func testAQueuedMessageThatMayRunOnItsOwnOffersRunSeparately() {
        let app: XCUIApplication = launchScene("n2-queue")
        XCTAssertTrue(app.navigationBars["Queued"].waitForExistence(timeout: 10))
        XCTAssertEqual(app.buttons.matching(identifier: "queue.apart").count, 1, "the first message may run separately, the second may not")
        let apart: XCUIElement = app.buttons["queue.apart"]
        XCTAssertTrue(apart.isHittable)
        XCTAssertGreaterThanOrEqual(apart.frame.height, 44, "a tap target of 44 pt")
        XCTAssertEqual(apart.label, "Run separately")
    }

    @MainActor
    private func waitUntil(seconds: Double, _ condition: () -> Bool) -> Bool {
        let deadline: Date = Date().addingTimeInterval(seconds)
        while !condition() {
            if Date() >= deadline { return false }
            usleep(100_000)
        }
        return true
    }
}
