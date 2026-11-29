import XCTest

@testable import DotEngine

/// An answer being written is read on from its last blocks (`readGrowing`): at every length it reads as the whole text
/// read at once.
final class MarkdownGrowingTests: XCTestCase {
    /// Texts whose earlier lines read differently as more is written: a list item continued by an indented line, a
    /// paragraph whose next line becomes a table's rule, a fence closed later, quotes, a heading, CRLF, a word of more
    /// than one byte.
    private let texts: [String] = [
        "# Title\nSome **bold** words\nand more.\n\n- one\n  continued\n- two\n1. first\n\n| A | B |\n|---|:-:|\n| 1 | 2 |\n| 3 |\n\n> quoted\n> more\n\n---\n```swift\nlet x = 1\n```\nAfter the code.",
        "Intro line\n| a | b |\n| --- | --- |\n| 1 | 2 |\n\nAnd a line\n| x | y |\n| -x | no rule |\n\nEnd.",
        "Line one\r\nLine two\r\n\r\n- item\r\n- item two\r\n  more of it\r\n\r\n## Héllo wörld 👋\r\nlast",
    ]

    func testAGrowingAnswerReadOnReadsAsTheWholeTextAtEveryLength() {
        for whole in texts {
            let characters: [Character] = Array(whole)
            for step in [1, 2, 3, 5, 8, 13] {
                var read: GrowingMarkdown? = nil
                var end: Int = 0
                while end <= characters.count {
                    let text: String = String(characters[0..<end])
                    read = readGrowing(read, text)
                    XCTAssertEqual(read?.blocks, markdownBlocks(text), "step \(step) at \(end): \(text.prefix(30))")
                    end = end == characters.count ? end + 1 : min(characters.count, end + step)
                }
            }
        }
    }

    func testATextThatDoesNotBeginWithTheOneBeforeIsReadWhole() {
        let first: GrowingMarkdown = readGrowing(nil, "# One\n\nTwo\n\nThree\n\nFour")
        XCTAssertEqual(readGrowing(first, "# Other\n\nwords").blocks, markdownBlocks("# Other\n\nwords"))
    }
}
