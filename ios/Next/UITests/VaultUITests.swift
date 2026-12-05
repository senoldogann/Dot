import XCTest

/// Settings › Vault on the fixture daemon (item 2118): an item is added, changed and deleted after a confirmation; a
/// card is checked as it is typed; the search finds by any word; the empty page follows the text size; and the page
/// opens over 200 items in a measured time.
final class VaultUITests: XCTestCase {
    private func launch(_ scene: String, extra: [String]) -> XCUIApplication {
        let app: XCUIApplication = XCUIApplication()
        app.launchArguments = ["-DotNextScene", scene, "-AppleLanguages", "(en)", "-AppleLocale", "en_US"] + extra
        app.launch()
        return app
    }

    private func shot(_ app: XCUIApplication, _ name: String) {
        let attachment: XCTAttachment = XCTAttachment(screenshot: app.screenshot())
        attachment.name = name
        attachment.lifetime = .keepAlways
        add(attachment)
    }

    private func gone(_ element: XCUIElement) -> Bool {
        let expectation: XCTNSPredicateExpectation = XCTNSPredicateExpectation(predicate: NSPredicate(format: "exists == false"), object: element)
        return XCTWaiter.wait(for: [expectation], timeout: 5) == .completed
    }

    /// Whether `element` exists within `seconds`, looked for every 50 ms.
    private func appears(_ element: XCUIElement, within seconds: TimeInterval) -> Bool {
        let deadline: Date = Date().addingTimeInterval(seconds)
        while !element.exists {
            if Date() >= deadline { return false }
            usleep(50_000)
        }
        return true
    }

    private func type(_ app: XCUIApplication, _ field: String, _ text: String) {
        let box: XCUIElement = app.descendants(matching: .any)[field].firstMatch
        XCTAssertTrue(box.waitForExistence(timeout: 5), field)
        box.tap()
        box.typeText(text)
    }

    func testALoginIsAddedChangedAndDeletedAfterAConfirmation() {
        let app: XCUIApplication = launch("settings-vault", extra: [])
        XCTAssertTrue(app.staticTexts["Logins · 1"].waitForExistence(timeout: 10))
        XCTAssertTrue(app.buttons["github.com, senol"].exists, "a login by its site over its username")
        shot(app, "vault-list")

        app.buttons["vault.new"].tap()
        app.buttons["Login"].tap()
        let save: XCUIElement = app.buttons["vaultForm.save"]
        XCTAssertTrue(save.waitForExistence(timeout: 5))
        XCTAssertFalse(save.isEnabled, "nothing to save before a site and a password")
        type(app, "vaultForm.website", "example.org")
        XCTAssertFalse(save.isEnabled, "a new login needs its password")
        type(app, "vaultForm.password", "correct horse")
        XCTAssertTrue(save.isEnabled)
        shot(app, "vault-new-login")
        save.tap()
        XCTAssertTrue(app.staticTexts["Login saved."].waitForExistence(timeout: 5))
        let made: XCUIElement = app.buttons["example.org, No username"]
        XCTAssertTrue(made.waitForExistence(timeout: 5))

        made.tap()
        let password: XCUIElement = app.secureTextFields["vaultForm.password"]
        XCTAssertTrue(password.waitForExistence(timeout: 5))
        XCTAssertEqual(password.placeholderValue, "Saved: write to change it", "the saved password is never shown back")
        XCTAssertFalse(app.buttons["vaultForm.save"].isEnabled, "nothing changed yet")
        type(app, "vaultForm.username", "owner")
        app.buttons["vaultForm.save"].tap()
        XCTAssertTrue(app.staticTexts["Login changed."].waitForExistence(timeout: 5))
        let changed: XCUIElement = app.buttons["example.org, owner"]
        XCTAssertTrue(changed.waitForExistence(timeout: 5))

        changed.tap()
        app.buttons["vaultForm.delete"].tap()
        XCTAssertTrue(app.staticTexts["Delete this login?"].waitForExistence(timeout: 5))
        app.buttons["Delete"].firstMatch.tap()
        XCTAssertTrue(app.staticTexts["Deleted."].waitForExistence(timeout: 5))
        XCTAssertTrue(gone(app.buttons["example.org, owner"]))
    }

    func testACardIsCheckedAsItIsTyped() {
        let app: XCUIApplication = launch("settings-vault", extra: [])
        XCTAssertTrue(app.buttons["vault.new"].waitForExistence(timeout: 10))
        app.buttons["vault.new"].tap()
        app.buttons["Card"].tap()
        type(app, "vaultForm.number", "4242424242424241")
        XCTAssertTrue(app.staticTexts["This number does not look right: check its digits."].waitForExistence(timeout: 5))
        let number: XCUIElement = app.textFields["vaultForm.number"]
        XCTAssertEqual(number.label, "Card number, Visa", "the brand by the first digits, said with the field's name")
        XCTAssertEqual(number.value as? String, "4242 4242 4242 4241", "grouped as the card prints it")
        number.typeText(XCUIKeyboardKey.delete.rawValue + "2")
        XCTAssertTrue(gone(app.staticTexts["This number does not look right: check its digits."]))
        type(app, "vaultForm.expiry", "0899")
        XCTAssertEqual(app.textFields["vaultForm.expiry"].value as? String, "08/99")
        XCTAssertTrue(app.staticTexts["This expiry is too far ahead for a card."].waitForExistence(timeout: 5))
        XCTAssertFalse(app.buttons["vaultForm.save"].isEnabled)
        shot(app, "vault-new-card-problems")
    }

    func testTheSearchFindsByAnyWordAndSaysWhenNothingMatches() {
        let app: XCUIApplication = launch("settings-vault", extra: [])
        let search: XCUIElement = app.searchFields["Search the vault"]
        XCTAssertTrue(search.waitForExistence(timeout: 10))
        search.tap()
        search.typeText("oulu")
        XCTAssertTrue(app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", "Home")).firstMatch.waitForExistence(timeout: 5), "a contact by its city")
        XCTAssertTrue(gone(app.buttons["github.com, senol"]))
        search.typeText(" nowhere")
        XCTAssertTrue(app.staticTexts["No results for “oulu nowhere”"].waitForExistence(timeout: 5))
    }

    /// The empty page at the largest accessibility text size: its words are whole and inside the window.
    func testTheEmptyVaultSaysHowToAddAtTheLargestTextSize() {
        let app: XCUIApplication = launch("settings-vault-empty", extra: ["-UIPreferredContentSizeCategoryName", "UICTContentSizeCategoryAccessibilityXXXL"])
        let title: XCUIElement = app.staticTexts["Nothing saved yet"]
        XCTAssertTrue(title.waitForExistence(timeout: 10))
        let detail: XCUIElement = app.staticTexts["Add a login, a card or contact details with New item."]
        XCTAssertTrue(detail.exists)
        let window: CGRect = app.windows.firstMatch.frame
        for element in [title, detail] {
            XCTAssertTrue(window.contains(element.frame), "\(element.label) at \(element.frame) inside \(window)")
        }
        shot(app, "vault-empty-ax3")
    }

    /// The page opened from its row over 200 items, five times: the time from the tap to its first group, measured by
    /// XCUITest's clock, which includes XCUITest's own tap and wait for the app to settle, printed for the report. The
    /// slowest open must stay under 3 seconds, a bound for a page that drew every row at once or read the Mac twice. The
    /// group is looked for every 50 ms (`appears`), not with `waitForExistence`: its expectation is checked about once a
    /// second, and that second was 1.0 of the 2.4 s an open measured on the iOS 26.5 simulator (its check took 0.12 s),
    /// while the push waited for 0.87 s against 0.78 s for the pop back that loads nothing.
    func testTheVaultOpensOverTwoHundredItems() {
        let app: XCUIApplication = launch("settings-vault-many", extra: [])
        // The vault opens from Access's Passwords row (item 2649).
        let row: XCUIElement = app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", "Passwords,")).firstMatch
        XCTAssertTrue(row.waitForExistence(timeout: 10))
        let options: XCTMeasureOptions = XCTMeasureOptions()
        options.invocationOptions = [.manuallyStart, .manuallyStop]
        options.iterationCount = 5
        var took: [Double] = []
        measure(metrics: [XCTClockMetric()], options: options) {
            let start: Date = Date()
            startMeasuring()
            row.tap()
            XCTAssertTrue(appears(app.staticTexts["Logins · 198"], within: 10))
            stopMeasuring()
            took.append(Date().timeIntervalSince(start))
            app.navigationBars.buttons.element(boundBy: 0).tap()
            XCTAssertTrue(row.waitForExistence(timeout: 5))
        }
        let words: String = "VAULT open over 200 items, seconds: \(took.map { String(format: "%.3f", $0) }.joined(separator: " "))"
        print(words)
        add(XCTAttachment(string: words))
        XCTAssertLessThan(took.max() ?? .infinity, 3.0, words)
    }
}
