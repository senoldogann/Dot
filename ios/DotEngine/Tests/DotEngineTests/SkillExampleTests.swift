import Foundation
import XCTest

@testable import DotEngine

/// Try on a skill (item 2865): a skill's example prompt decodes when the daemon gives one, and the new chat's draft takes it
/// after what was typed, once.
final class SkillExampleTests: XCTestCase {
    private func skill(_ json: String) throws -> PaletteSkill { try JSONDecoder().decode(PaletteSkill.self, from: Data(json.utf8)) }

    func testASkillDecodesWithAndWithoutAnExample() throws {
        let with: PaletteSkill = try skill(#"{"name":"weekly-mail","description":"Send the weekly mail.","example":"Send this week's mail."}"#)
        XCTAssertEqual(with.example, "Send this week's mail.")
        XCTAssertNil(try skill(#"{"name":"plain","description":"No example.","example":null}"#).example)
        XCTAssertNil(try skill(#"{"name":"old","description":"From a daemon before the key."}"#).example)
    }

    func testTheExampleIsTrimmedAndAnEmptyOneIsNone() throws {
        XCTAssertEqual(skillExample(try skill(#"{"name":"a","description":"d","example":"  Send it.\n"}"#)), "Send it.")
        XCTAssertNil(skillExample(try skill(#"{"name":"a","description":"d","example":"   "}"#)))
        XCTAssertNil(skillExample(try skill(#"{"name":"a","description":"d"}"#)))
    }

    func testTheDraftTakesTheExampleAfterWhatWasTypedAndOnlyOnce() {
        XCTAssertEqual(draftWithExample("", example: "Send it."), "Send it.")
        XCTAssertEqual(draftWithExample("Hello \n", example: "Send it."), "Hello\n\nSend it.")
        XCTAssertEqual(draftWithExample("Hello\n\nSend it.", example: "Send it."), "Hello\n\nSend it.")
    }
}
