import Foundation

/// A choice for one message (item 251, after Claude Code's words): `ultrathink` asks the model for its Max level,
/// `ultracode` for its Extra high level and tells the run to split its independent parts across helpers; the chat keeps
/// its own level. The daemon's `OneMessage` (`llm/types.py`), as the web's `ONE_MESSAGE` (`efforts.js`) offers them.
public enum OneMessage: String, CaseIterable, Sendable {
    case ultrathink
    case ultracode

    /// The reasoning level the choice asks of the model; a model without it does not offer the choice.
    public var level: String {
        switch self {
        case .ultrathink: "max"
        case .ultracode: "xhigh"
        }
    }

    /// The choices a model with these reasoning levels offers, in the web's order.
    public static func offered(efforts: [String]) -> [OneMessage] {
        allCases.filter { efforts.contains($0.level) }
    }

    /// The choice a message's words name (item 259): `ultrathink` or `ultracode` as a whole word of its own, any case,
    /// the first of the two when both are there; `nil` for neither. The word stays in the text, as on the web.
    public static func typed(in text: String) -> OneMessage? {
        let found: [(choice: OneMessage, at: String.Index)] = allCases.compactMap { choice in
            wholeWord(choice.rawValue, in: text).map { (choice, $0) }
        }
        return found.min { $0.at < $1.at }?.choice
    }

    private static func wholeWord(_ word: String, in text: String) -> String.Index? {
        var searched: Range<String.Index> = text.startIndex..<text.endIndex
        while let hit = text.range(of: word, options: [.caseInsensitive], range: searched) {
            let before: Character? = hit.lowerBound == text.startIndex ? nil : text[text.index(before: hit.lowerBound)]
            let after: Character? = hit.upperBound == text.endIndex ? nil : text[hit.upperBound]
            if !isWordPart(before), !isWordPart(after) { return hit.lowerBound }
            searched = hit.upperBound..<text.endIndex
        }
        return nil
    }

    /// A letter, a digit or `_`, as the web's `[\\p{L}\\p{N}_]`.
    private static func isWordPart(_ character: Character?) -> Bool {
        guard let character else { return false }
        return character == "_" || character.isLetter || character.isNumber
    }
}
