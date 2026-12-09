import Foundation

// Dot's welcome on an empty Dot (item 2185, the phone's side of item 2184): the greeting cut into the pieces it streams
// in, the pause after each, and which starters the new chat offers. The words are the app's catalogue's; this file
// holds no words, so that it can be tested alone.

/// The daemon sends stable IDs, never draft words or role text. Older daemons have a plain deck.
public enum ChatStarter: String, Sendable, Hashable {
    case mail, calendar, downloads, cartoon, week, draft, ideas, explain

    public static let plain: [Self] = [.week, .draft, .ideas, .explain]

    public static func cards(_ deck: [String]?, light: Bool) -> [Self] {
        let known: [Self] = (deck ?? []).compactMap(Self.init(rawValue:))
        var seen: Set<Self> = []
        return Array((known + plain).filter { (!light || plain.contains($0)) && seen.insert($0).inserted }.prefix(6))
    }
}

/// The greeting's pieces as they stream in: each word with the space before and after it, so that joined they are the
/// text.
public func welcomeChunks(_ text: String) -> [String] {
    var chunks: [String] = []
    var current: String = ""
    var inSpaceAfterWord: Bool = false
    for character in text {
        if character.isWhitespace {
            current.append(character)
            if !current.trimmingCharacters(in: .whitespaces).isEmpty { inSpaceAfterWord = true }
        } else {
            if inSpaceAfterWord {
                chunks.append(current)
                current = ""
                inSpaceAfterWord = false
            }
            current.append(character)
        }
    }
    if !current.isEmpty { chunks.append(current) }
    return chunks
}

/// The pause after each piece, in milliseconds: longer after a sentence's end or a dash, then after a comma.
public func welcomePauses(_ chunks: [String]) -> [Int] {
    chunks.map { chunk in
        let word: String = chunk.trimmingCharacters(in: .whitespaces)
        if word == "—" || word.hasSuffix(".") || word.hasSuffix("!") || word.hasSuffix("?") || word.hasSuffix("…") { return 320 }
        if word.hasSuffix(",") || word.hasSuffix(";") || word.hasSuffix(":") { return 140 }
        return 45
    }
}
