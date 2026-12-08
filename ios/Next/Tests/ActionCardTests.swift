import DotEngine
import XCTest

@testable import DotNext

/// Item 2942: the settings an action card opens are the five the daemon lists, in the phone's own words, each with the
/// page the phone opens for it, so a run writes no label and no address; any other id is no setting.
final class ActionCardTests: XCTestCase {
    func testEverySettingTheDaemonListsHasTheNameLineAndPageOfThePhonesOwn() throws {
        XCTAssertEqual(ShownAction.settings, ["access", "browser", "connectors", "keys", "schedules"])
        for id in ShownAction.settings {
            let setting: ActionSetting = try XCTUnwrap(ActionSetting.of(id), id)
            XCTAssertFalse(setting.title.isEmpty || setting.line.isEmpty || setting.symbol.isEmpty, id)
        }
        XCTAssertEqual(ActionSetting.of("access")?.page, .access)
        XCTAssertEqual(ActionSetting.of("browser")?.page, .browser)
        XCTAssertEqual(ActionSetting.of("keys")?.page, .keys)
        XCTAssertEqual(ActionSetting.of("schedules")?.page, .schedules)
        // Connectors is the Connect apps sheet, not a page of the stack.
        XCTAssertNotNil(ActionSetting.of("connectors"))
        XCTAssertNil(ActionSetting.of("connectors")?.page)
    }

    func testAnIdTheDaemonDoesNotListIsNoSetting() {
        for id in ["vault", "github", "", "ACCESS", "https://example.com"] {
            XCTAssertNil(ActionSetting.of(id), id)
            XCTAssertNil(ShownAction(card: .object(["kind": .string("action"), "action": .string("open_setting"), "target": .string(id)])), id)
        }
    }
}
