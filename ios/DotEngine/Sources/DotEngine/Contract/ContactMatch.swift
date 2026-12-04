import Foundation

/// Which contacts a search finds (item 2621, `docs/phone.md`), so that no query lists the address book: an email
/// matches a contact's email exactly, case aside; a phone number (only digits and `+ - ( ) .` and spaces, at least 4
/// digits) matches a number whose digits are the same, or end with the other's when the shorter has 7 or more (a
/// country code, a leading 0); anything else is words, each of which must start a word of the contact's name, nickname
/// or organization, case and accents aside. Pure.
public enum ContactMatch: Equatable, Sendable {
    case email(String)
    case phone(String)
    case words([String])

    /// The fewest digits a number query names.
    public static let fewestDigits: Int = 4
    /// The fewest digits the shorter of two numbers has for one to end with the other.
    public static let fewestEndingDigits: Int = 7
    private static let phoneMarks: Set<Character> = ["+", "-", "(", ")", ".", " "]

    /// The kind of search `query` is; `nil` for one that would match nobody (empty, or a number of too few digits).
    public static func of(_ query: String) -> ContactMatch? {
        let said: String = query.trimmingCharacters(in: .whitespacesAndNewlines)
        // Each word names at least two characters (the daemon's `FEWEST_CONTACT_CHARS`): "a b" would match most of the book.
        guard !said.isEmpty, said.split(whereSeparator: \.isWhitespace).allSatisfy({ $0.count >= 2 }) else { return nil }
        if said.contains("@") { return said.count < 3 ? nil : .email(said.lowercased()) }
        if !said.isEmpty, said.allSatisfy({ $0.isASCII && ($0.isNumber || phoneMarks.contains($0)) }) {
            let digits: String = Self.digits(said)
            return digits.count < fewestDigits ? nil : .phone(digits)
        }
        let words: [String] = Self.words(said)
        return words.isEmpty ? nil : .words(words)
    }

    /// Whether a contact of these names, emails and numbers matches.
    public func matches(names: [String], emails: [String], phones: [String]) -> Bool {
        switch self {
        case .email(let wanted):
            return emails.contains { $0.trimmingCharacters(in: .whitespaces).lowercased() == wanted }
        case .phone(let wanted):
            return phones.contains { Self.sameNumber(Self.digits($0), wanted) }
        case .words(let wanted):
            let held: [String] = names.flatMap(Self.words)
            return wanted.allSatisfy { word in held.contains { $0.hasPrefix(word) } }
        }
    }

    static func digits(_ text: String) -> String { String(text.filter { $0.isASCII && $0.isNumber }) }

    /// Whether two numbers' digits are one number: the same, or, their leading zeros aside (a trunk 0, an
    /// international 00), one ending with the other when the shorter has `fewestEndingDigits` or more.
    static func sameNumber(_ one: String, _ other: String) -> Bool {
        if one == other { return !one.isEmpty }
        let first: String = String(one.drop { $0 == "0" })
        let second: String = String(other.drop { $0 == "0" })
        let (short, long): (String, String) = first.count < second.count ? (first, second) : (second, first)
        return short.count >= fewestEndingDigits && long.hasSuffix(short)
    }

    /// The words of `text`, case and accents folded (Turkish's dotless ı as i, so "Işık" and "ışık" are one), cut at
    /// anything that is not a letter or a digit.
    static func words(_ text: String) -> [String] {
        text.folding(options: [.caseInsensitive, .diacriticInsensitive], locale: Locale(identifier: "en_US_POSIX"))
            .lowercased()
            .replacingOccurrences(of: "ı", with: "i")
            .split { !$0.isLetter && !$0.isNumber }
            .map(String.init)
    }
}
