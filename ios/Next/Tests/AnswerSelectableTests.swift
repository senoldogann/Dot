import DotEngine
import XCTest

@testable import DotNext

/// The Select text sheet's words for an answer (owner, 2026-12-08): the answer as the chat draws it, no markdown marker.
final class AnswerSelectableTests: XCTestCase {
    private let markdown: String = """
        # Plan

        This is **bold**, `code` and [a link](https://nodejs.org/en/blog).

        - first item
        - second item

        1. one
        2. two

        ```swift
        let x = 1
        ```
        """

    func testNoMarkdownMarkerIsLeft() {
        let words: String = String(selectableAnswer(markdown).characters)
        for marker in ["**", "`", "# ", "- ", "](", "```"] {
            XCTAssertFalse(words.contains(marker), "\(marker) must not show: \(words)")
        }
        XCTAssertTrue(words.contains("This is bold, code and"))
        XCTAssertTrue(words.contains("• first item\n• second item"))
        XCTAssertTrue(words.contains("1. one\n2. two"))
        XCTAssertTrue(words.contains("let x = 1"))
    }

    func testBoldCodeAndLinksKeepTheirLook() {
        let text: AttributedString = selectableAnswer(markdown)
        func intent(of word: String) -> InlinePresentationIntent? {
            text.runs.first { String(text[$0.range].characters).contains(word) }?.inlinePresentationIntent
        }
        XCTAssertEqual(intent(of: "bold")?.contains(.stronglyEmphasized), true)
        XCTAssertEqual(intent(of: "code")?.contains(.code), true)
        XCTAssertEqual(intent(of: "Plan")?.contains(.stronglyEmphasized), true, "a heading is shown strong")
        XCTAssertEqual(intent(of: "let x")?.contains(.code), true, "a code block is shown as code")
        XCTAssertTrue(text.runs.contains { $0.link != nil }, "a link stays a link")
    }

    func testATableIsOneLinePerRowAndAWholeAnswerIsOneRun() {
        let words: String = String(selectableAnswer("| a | b |\n|---|---|\n| 1 | 2 |\n\nAfter.").characters)
        XCTAssertEqual(words, "a  |  b\n1  |  2\n\nAfter.")
        XCTAssertEqual(String(selectableAnswer("").characters), "")
    }
}
