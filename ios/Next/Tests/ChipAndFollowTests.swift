import XCTest

@testable import DotNext

/// The pure rules behind the composer's expanded model chip (item 1991) and the chat's follow of new words.
final class ChipAndFollowTests: XCTestCase {
    func testAModelNameLosesAProviderNameInFrontOfIt() {
        XCTAssertEqual(modelNameWithoutProvider("Anthropic · Opus 5.5", provider: "anthropic"), "Opus 5.5")
        XCTAssertEqual(modelNameWithoutProvider("Claude Code: Opus", provider: "claude_code"), "Opus")
        XCTAssertEqual(modelNameWithoutProvider("DeepSeek V4.1 Flash", provider: "opencode_go"), "DeepSeek V4.1 Flash")
        XCTAssertEqual(modelNameWithoutProvider("Opus 5.5", provider: "anthropic"), "Opus 5.5")
        XCTAssertEqual(modelNameWithoutProvider("Anthropic", provider: "anthropic"), "Anthropic", "a label that is only the provider is kept")
        XCTAssertEqual(modelNameWithoutProvider("Anthropicus 3", provider: "anthropic"), "Anthropicus 3", "a longer word is not the provider")
        XCTAssertEqual(modelNameWithoutProvider("Mistral Large", provider: "mistral"), "Mistral Large", "a model named like its provider keeps its name")
        XCTAssertEqual(modelNameWithoutProvider("Mistral-Large", provider: "mistral"), "Mistral-Large", "a bare hyphen inside a name is no separator")
        XCTAssertEqual(modelNameWithoutProvider("Mistral–Large", provider: "mistral"), "Mistral–Large", "nor is a bare dash")
        XCTAssertEqual(modelNameWithoutProvider("Anthropic: Opus 5.5", provider: "anthropic"), "Opus 5.5")
        XCTAssertEqual(modelNameWithoutProvider("Anthropic - Opus 5.5", provider: "anthropic"), "Opus 5.5", "a dash with a space on both sides separates")
        XCTAssertEqual(modelNameWithoutProvider("Anthropic/Opus 5.5", provider: "anthropic"), "Opus 5.5")
    }

    func testTheChipsGreyWordsAreTheLevelAndFast() {
        // Said in the language the app runs in: the level's own word, then "Fast".
        let fast: String = String(localized: "Fast", comment: "The composer's model chip: fast mode is on")
        XCTAssertEqual(chipDetail(mode: .auto, effort: "medium", once: nil, fast: true), effortTitle("medium") + " " + fast)
        XCTAssertEqual(chipDetail(mode: .auto, effort: "high", once: nil, fast: false), effortTitle("high"))
        XCTAssertEqual(chipDetail(mode: .auto, effort: nil, once: nil, fast: true), fast)
        XCTAssertNil(chipDetail(mode: .auto, effort: nil, once: nil, fast: false))
    }

    /// The mode a chat names comes first, Auto unsaid; a choice for one message stands for the level (item 2204).
    func testTheChipsGreyWordsNameTheModeAndTheChoiceForOneMessage() {
        XCTAssertEqual(chipDetail(mode: .research, effort: "high", once: nil, fast: false), ChatModeChoice.research.title + " · " + effortTitle("high"))
        XCTAssertEqual(chipDetail(mode: .chat, effort: nil, once: nil, fast: false), ChatModeChoice.chat.title)
        XCTAssertEqual(chipDetail(mode: .auto, effort: "high", once: "ultrathink", fast: false), oneMessageTitle(.ultrathink))
    }
}
