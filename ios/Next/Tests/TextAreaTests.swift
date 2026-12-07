import SwiftUI
import UIKit
import XCTest

@testable import DotNext

/// Item 2779: the chat, the chat list and the details each take a font and a size, as the web's Appearance does. The size is
/// steps over the app's text size on the Dynamic Type scale, so it moves with the owner's (or the iPhone's) choice.
final class TextAreaTests: XCTestCase {
    func testZeroStepsIsTheAppTextSizeItself() {
        for size in DynamicTypeSize.allCases {
            XCTAssertEqual(TextAreaSize.resolved(base: size, steps: 0), size, "\(size)")
        }
    }

    func testAStepMovesOneSizeOnTheDynamicTypeScale() {
        XCTAssertEqual(TextAreaSize.resolved(base: .large, steps: 1), .xLarge)
        XCTAssertEqual(TextAreaSize.resolved(base: .large, steps: 3), .xxxLarge)
        XCTAssertEqual(TextAreaSize.resolved(base: .large, steps: -2), .small)
        // It counts from whatever the app's size is, an accessibility size included.
        XCTAssertEqual(TextAreaSize.resolved(base: .xxxLarge, steps: 1), .accessibility1)
        XCTAssertEqual(TextAreaSize.resolved(base: .accessibility2, steps: -1), .accessibility1)
    }

    func testStepsOutsideTheSliderCountAsItsEnds() {
        XCTAssertEqual(TextAreaSize.resolved(base: .large, steps: 40), TextAreaSize.resolved(base: .large, steps: 3))
        XCTAssertEqual(TextAreaSize.resolved(base: .large, steps: -40), TextAreaSize.resolved(base: .large, steps: -2))
    }

    func testTheEndsOfTheScaleHold() {
        XCTAssertEqual(TextAreaSize.resolved(base: .xSmall, steps: -2), .xSmall)
        XCTAssertEqual(TextAreaSize.resolved(base: .accessibility5, steps: 3), .accessibility5)
        XCTAssertEqual(TextAreaSize.resolved(base: .accessibility4, steps: 3), .accessibility5)
    }

    func testALargerStepDrawsALargerRoleAtTheSameTextSize() {
        let own: CGFloat = TypeRole.body.scaled(at: .large).size
        let larger: CGFloat = TypeRole.body.scaled(at: TextAreaSize.resolved(base: .large, steps: 1)).size
        let smaller: CGFloat = TypeRole.body.scaled(at: TextAreaSize.resolved(base: .large, steps: -1)).size
        XCTAssertGreaterThan(larger, own)
        XCTAssertLessThan(smaller, own)
    }

    func testTheSliderOffersTwoSmallerAndThreeLarger() {
        XCTAssertEqual(Array(TextAreaSize.steps), [-2, -1, 0, 1, 2, 3])
    }

    func testTheFacesAreTheOnesThePhoneCanDraw() {
        XCTAssertEqual(TextFace.allCases.map(\.rawValue), ["system", "rounded", "serif", "mono"])
        XCTAssertEqual(TextFace.allCases.map(\.design), [.default, .rounded, .serif, .monospaced])
        XCTAssertNil(TextFace(rawValue: "comic"), "a value kept that is no face reads as none, and the area draws in the system's")
        XCTAssertEqual(Set(TextFace.allCases.map(\.title)).count, TextFace.allCases.count, "each face has a title of its own")
    }

    func testEachFaceMakesAFontOfTheAskedSize() {
        for face in TextFace.allCases {
            XCTAssertEqual(face.uiFont(size: 16, weight: .regular).pointSize, 16, accuracy: 0.01, "\(face)")
            XCTAssertGreaterThan(face.uiFont(size: 16, weight: .regular).lineHeight, 16, "\(face)")
        }
        // The monospaced face gives every glyph one width; the system's does not.
        func width(_ glyph: String, _ face: TextFace) -> CGFloat {
            (glyph as NSString).size(withAttributes: [.font: face.uiFont(size: 16, weight: .regular)]).width
        }
        XCTAssertEqual(width("i", .mono), width("W", .mono), accuracy: 0.01)
        XCTAssertNotEqual(width("i", .system), width("W", .system), accuracy: 0.5)
    }

    func testEveryAreaKeepsItsChoicesUnderKeysOfItsOwn() {
        XCTAssertEqual(TextArea.allCases.map(\.rawValue), ["chat", "list", "details"])
        let keys: [String] = TextArea.allCases.flatMap { [$0.faceKey, $0.stepsKey] }
        XCTAssertEqual(Set(keys).count, keys.count)
        XCTAssertEqual(TextArea.chat.faceKey, "textFace.chat")
        XCTAssertEqual(TextArea.details.stepsKey, "textSteps.details")
        XCTAssertEqual(Set(TextArea.allCases.map(\.title)).count, TextArea.allCases.count)
    }

    func testTheChoicesAreKeptInUserDefaultsAsTheirRawValues() throws {
        let suite: String = "TextAreaTests.\(UUID().uuidString)"
        let defaults: UserDefaults = try XCTUnwrap(UserDefaults(suiteName: suite))
        defer { defaults.removePersistentDomain(forName: suite) }
        defaults.set(TextFace.serif.rawValue, forKey: TextArea.list.faceKey)
        defaults.set(2, forKey: TextArea.list.stepsKey)
        XCTAssertEqual(TextFace(rawValue: defaults.string(forKey: TextArea.list.faceKey) ?? ""), .serif)
        XCTAssertEqual(TextAreaSize.resolved(base: .large, steps: defaults.integer(forKey: TextArea.list.stepsKey)), .xxLarge)
        // Nothing kept for the chat: the system's font at the text size.
        XCTAssertNil(defaults.string(forKey: TextArea.chat.faceKey))
        XCTAssertEqual(defaults.integer(forKey: TextArea.chat.stepsKey), 0)
    }
}
