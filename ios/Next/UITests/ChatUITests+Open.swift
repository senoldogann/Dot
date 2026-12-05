import XCTest

/// The open and typing checks of a big chat (item 2633, the owner's report of 2026-12-04: the Engineering team's chat
/// froze, also while typing). The fixture `n2-team` is that chat at its size (`TeamChat`: 45 runs, 55 helpers, about
/// 19,000 events, 559 blocks in Hide all). `scripts/open_check.sh` runs these and prints the app's lines (`OpenMeter`,
/// `TypeMeter`); the checks below hold what does not depend on the machine's speed: how much of the chat is made. Part of
/// `ChatUITests`, so that the iOS workflow's chat part runs them.
@MainActor
extension ChatUITests {
    private func launchedBig(_ extra: [String]) -> XCUIApplication {
        let app: XCUIApplication = XCUIApplication()
        app.launchArguments = ["-DotNextScene", "n2-team", "-AppleLanguages", "(en)", "-AppleLocale", "en_US"] + extra
        app.launch()
        return app
    }

    /// The opens' lines, read once they were all measured: no query while the app opens the chat, since a query walks
    /// the app's whole accessibility tree on its main thread.
    private func measuredOpens(_ app: XCUIApplication, rounds: Int) -> [String] {
        sleep(UInt32(4 + rounds * 4))
        let opens: XCUIElement = app.staticTexts["debug.opens"]
        XCTAssertTrue(opens.waitForExistence(timeout: 120), "the opens were measured")
        let lines: [String] = opens.label.split(separator: "\n").map(String.init)
        print("open-check\n" + lines.joined(separator: "\n"))
        XCTAssertEqual(lines.count, rounds, "a line for each open: \(lines)")
        return lines
    }

    private func meterValue(_ name: String, of line: String) -> Int {
        line.split(separator: " ").first { $0.hasPrefix(name + "=") }.flatMap { Int($0.dropFirst(name.count + 1)) } ?? -1
    }

    /// The big chat opens with its newest blocks, at its end and at a message left two runs up (item 2577's place), and
    /// makes the views of those alone. Before item 2633 it drew all 559 blocks, and opened at a kept place it made 2,297
    /// row views each time (the main thread blocked for 750 ms on the iPhone 17 Pro simulator, 250 ms after).
    ///
    /// The first open after launch, at the end, blocks the main thread little more than the opens after it (item 2637:
    /// the chat screen is made once, unseen, after launch): at most twice the slowest of them and 100 ms. Without the
    /// warm-up the first blocked it for 550 to 650 ms on the iPhone 17 Pro simulator against 100 to 130 ms for the next,
    /// the Swift runtime making the screen's view types; a ratio, so that a slower machine holds it as well.
    func testTheBigChatOpensWithItsNewestBlocks() throws {
        for place in [nil, "u:run_t42"] as [String?] {
            let app: XCUIApplication = launchedBig(["-DotNextOpenMeter", "3"] + (place.map { ["-DotNextOpenPlace", $0] } ?? []))
            let lines: [String] = measuredOpens(app, rounds: 3)
            for line in lines {
                XCTAssertLessThanOrEqual(meterValue("blocks", of: line), 60, "the newest blocks, not all 559: \(line)")
                XCTAssertGreaterThan(meterValue("blocks", of: line), 0, line)
                XCTAssertLessThanOrEqual(meterValue("rows_made", of: line), 250, "the views of the drawn blocks alone: \(line)")
            }
            if place == nil, let first = lines.first {
                let next: Int = lines.dropFirst().map { meterValue("blocked_ms", of: $0) }.max() ?? -1
                XCTAssertGreaterThan(next, 0, "the opens after the first were measured: \(lines)")
                XCTAssertLessThanOrEqual(
                    meterValue("blocked_ms", of: first), 2 * next + 100, "the first open after launch is about as fast as the next: \(lines)")
            }
            app.terminate()
        }
    }

    /// Typing in the big chat's composer does not draw the chat screen again: the transcript stands still while the words
    /// change (the render meter counts the screen's body). Before item 2633 each key built the whole transcript again: 44
    /// drawings of the screen for these 115 keys, the main thread blocked 466 ms a second.
    func testTypingDoesNotDrawTheChatAgain() throws {
        let app: XCUIApplication = launchedBig(["-DotNextRenderMeter", "1", "-DotNextTypeMeter", "1"])
        let field: XCUIElement = app.descendants(matching: .any).matching(identifier: "composer.field").firstMatch
        XCTAssertTrue(field.waitForExistence(timeout: 60), "the composer")
        let meter: XCUIElement = app.staticTexts["debug.renders"]
        XCTAssertTrue(meter.waitForExistence(timeout: 30), "the render meter")
        field.tap()
        sleep(2)
        let before: Int = Int(meter.label) ?? -1
        let words: String = "Measure the encoder again at 16 kHz and say which part of the second is the network, then try the smaller model too"
        field.typeText(words)
        sleep(2)
        let after: Int = Int(meter.label) ?? -1
        print("typing-check screen_renders_during_\(words.count)_keys=\(after - before)")
        XCTAssertGreaterThanOrEqual(before, 0)
        XCTAssertLessThanOrEqual(after - before, 2, "typing draws the composer, not the chat screen")
    }
}
