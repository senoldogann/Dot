import Foundation

// Dot's welcome on an empty Dot (item 2185, the phone's side of item 2184): the greeting cut into the pieces it streams
// in, the pause after each, and which starters the new chat offers. The words are the app's catalogue's; this file
// holds no words, so that it can be tested alone.

/// A starter of the welcome: a prompt that fills the composer, or Google's setup (the Connect apps sheet).
public enum WelcomeStarter: String, Sendable, CaseIterable {
    case mail, calendar, google, downloads, abilities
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

/// The starters of an empty Dot's new chat: the inbox and the day when Google is ready for Dot, else Google's setup,
/// then what needs nothing set up. `googleReady` is nil when the connections could not be read: neither is offered.
public func welcomeStarters(googleReady: Bool?) -> [WelcomeStarter] {
    switch googleReady {
    case .some(true): [.mail, .calendar, .downloads, .abilities]
    case .some(false): [.google, .downloads, .abilities]
    case .none: [.downloads, .abilities]
    }
}

/// Whether Google is ready for Dot in `connections`: signed in in Dot's browser, or lent by the owner's Chrome.
public func googleIsReady(_ connections: ConnectionsView) -> Bool {
    connections.apps.contains { $0.id == "google" && ($0.state == "signed_in" || $0.state == "lent") }
}
