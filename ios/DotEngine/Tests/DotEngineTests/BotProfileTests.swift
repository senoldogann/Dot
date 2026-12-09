import Foundation
import XCTest
@testable import DotEngine

final class BotProfileTests: XCTestCase {
    func testStatusUsesConnectionAndExistingChatState() {
        XCTAssertEqual(BotProfileStatus(connected: false, state: .needsYou), .offline)
        XCTAssertEqual(BotProfileStatus(connected: true, state: .needsYou), .waiting)
        XCTAssertEqual(BotProfileStatus(connected: true, state: .working), .working)
        XCTAssertEqual(BotProfileStatus(connected: true, state: .waitingOnHelpers(1)), .working)
        XCTAssertEqual(BotProfileStatus(connected: true, state: .waiting("Scheduled check")), .connected)
        XCTAssertEqual(BotProfileStatus(connected: true, state: .rest), .connected)
    }

    func testCapabilitiesRespectBotToolsAndOlderDaemons() throws {
        let wire: String = """
        {
          "skills": [{"name": "Write a memo", "description": "Help with notes"}],
          "accounts": [{"address": "owner@example.test", "provider_name": "Mail account", "reads": "mail"}],
          "servers": [
            {"name": "work-board", "tools": [{"name": "board_read"}]},
            {"name": "stale", "tools": []}
          ]
        }
        """
        let decoder = JSONDecoder()
        let palette = try decoder.decode(PaletteView.self, from: Data(wire.utf8))
        let limited = BotProfileCapabilities(allowed: ["mail_read", "skill"], palette: palette)
        XCTAssertEqual(limited.apps, ["Mail account"])
        XCTAssertEqual(limited.skills, ["Write a memo"])
        let board = BotProfileCapabilities(allowed: ["board_read"], palette: palette)
        XCTAssertEqual(board.apps, ["Work Board"])
        XCTAssertTrue(board.skills.isEmpty)
        let older = try decoder.decode(PaletteView.self, from: Data(#"{"skills":[],"accounts":[]}"#.utf8))
        XCTAssertTrue(BotProfileCapabilities(allowed: [], palette: older).apps.isEmpty)
    }
}
