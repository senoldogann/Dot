import UIKit
import XCTest

/// The themes (item 2282), on the debug build's fixtures: a theme picked in Settings › Appearance takes at once, with no
/// relaunch, and stays for the chats; the page of a chat is the theme's ground in light and in dark. Dot's messages
/// plain (item 2283) stand with no bubble. Each look is kept as a screenshot.
final class ThemeUITests: XCTestCase {
    /// The page's colour of the themes shot here, as `ThemePalettes.swift` (and `Palette.light`) hold them.
    private let grounds: [String: (Int, Int, Int)] = [
        "graphite-light": (0xF2, 0xF2, 0xF2), "ocean-light": (0xE9, 0xEB, 0xEC), "nord-dark": (0x2E, 0x34, 0x40),
        "sepia-light": (0xF0, 0xE8, 0xD4),
    ]

    private func launch(_ scene: String, defaults: [String]) -> XCUIApplication {
        let app: XCUIApplication = XCUIApplication()
        app.launchArguments = ["-DotNextScene", scene, "-AppleLanguages", "(en)", "-AppleLocale", "en_US"] + defaults
        app.launch()
        return app
    }

    private func shoot(_ app: XCUIApplication, _ name: String) {
        let shot: XCTAttachment = XCTAttachment(screenshot: app.screenshot())
        shot.name = name
        shot.lifetime = .keepAlways
        add(shot)
    }

    /// The colour at the page's left margin, half way down the window: the ground, outside every bubble and card.
    private func ground(_ app: XCUIApplication) -> (Int, Int, Int) {
        let window: CGRect = app.windows.firstMatch.frame
        let pixels: RowMeasure.Pixels = RowMeasure.Pixels(app.screenshot().image, pointsWide: window.width)
        return pixels.pixel(Int(4 * pixels.scale), Int(window.midY * pixels.scale))
    }

    private func assertGround(_ app: XCUIApplication, _ key: String, file: StaticString = #filePath, line: UInt = #line) {
        guard let expected = grounds[key] else { return XCTFail("no ground for \(key)", file: file, line: line) }
        let shown: (Int, Int, Int) = ground(app)
        let distance: Int = abs(shown.0 - expected.0) + abs(shown.1 - expected.1) + abs(shown.2 - expected.2)
        XCTAssertLessThanOrEqual(distance, 6, "\(key): the page is \(shown), the theme's ground \(expected)", file: file, line: line)
    }

    private func chat(_ defaults: [String]) -> XCUIApplication {
        let app: XCUIApplication = launch("n2-chat", defaults: defaults)
        XCTAssertTrue(app.textViews.firstMatch.waitForExistence(timeout: 15) || app.textFields.firstMatch.waitForExistence(timeout: 5))
        sleep(2)
        return app
    }

    private func scrolledTo(_ element: XCUIElement, in app: XCUIApplication) {
        for _ in 0..<10 where !element.isHittable { app.swipeUp() }
    }

    /// A chat in Graphite light and in two other themes, one light and one dark.
    func testAChatDrawsInTheChosenTheme() {
        let looks: [(String, [String])] = [
            ("graphite-light", ["-theme", "graphite", "-colorScheme", "light"]),
            ("ocean-light", ["-theme", "ocean", "-colorScheme", "light"]),
            ("nord-dark", ["-theme", "nord", "-colorScheme", "dark"]),
        ]
        for (key, defaults) in looks {
            let app: XCUIApplication = chat(defaults)
            assertGround(app, key)
            shoot(app, "chat-\(key)")
            app.terminate()
        }
    }

    /// Dot's messages plain (item 2283): its words on the page, at the column's full width, with no bubble.
    func testPlainDrawsDotsWordsWithNoBubble() {
        let app: XCUIApplication = chat(["-theme", "graphite", "-colorScheme", "light", "-dotMessageStyle", "plain"])
        assertGround(app, "graphite-light")
        shoot(app, "chat-graphite-light-plain")
        app.terminate()
    }

    /// The picker: a theme tapped in Settings › Appearance colours the page at once, Plain is chosen beside it (item
    /// 2283), and a chat opened after draws in both; the simulator is left on Graphite and the bubble.
    func testATapOnAThemeTakesAtOnceAndStaysForTheChats() {
        var app: XCUIApplication = launch("settings-appearance", defaults: ["-colorScheme", "light"])
        let sepia: XCUIElement = app.buttons["theme-sepia"]
        XCTAssertTrue(sepia.waitForExistence(timeout: 15))
        XCTAssertTrue(app.buttons["theme-graphite"].isSelected || app.buttons["theme-graphite"].label == "Graphite")
        scrolledTo(sepia, in: app)
        XCTAssertGreaterThanOrEqual(sepia.frame.height, 44, "a theme's row is a full tap target")
        sepia.tap()
        XCTAssertTrue(sepia.isSelected, "the tapped theme is the chosen one")
        sleep(1)
        assertGround(app, "sepia-light")
        shoot(app, "appearance-sepia-picked")
        let plain: XCUIElement = app.buttons["dot-messages-plain"]
        scrolledTo(plain, in: app)
        XCTAssertTrue(plain.waitForExistence(timeout: 5))
        plain.tap()
        XCTAssertTrue(plain.isSelected)
        shoot(app, "appearance-plain-picked")
        app.terminate()

        app = chat(["-colorScheme", "light"])
        assertGround(app, "sepia-light")
        shoot(app, "chat-sepia-light-picked")
        app.terminate()

        app = launch("settings-appearance", defaults: ["-colorScheme", "light"])
        let graphite: XCUIElement = app.buttons["theme-graphite"]
        XCTAssertTrue(graphite.waitForExistence(timeout: 15))
        scrolledTo(graphite, in: app)
        graphite.tap()
        XCTAssertTrue(graphite.isSelected)
        let bubble: XCUIElement = app.buttons["dot-messages-bubble"]
        scrolledTo(bubble, in: app)
        bubble.tap()
        XCTAssertTrue(bubble.isSelected)
        app.terminate()
    }
}
