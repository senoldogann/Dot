import Foundation

/// A section of a details sheet as the viewer has it (item 2174, the phone's side of item 2173): its id and whether it
/// is shown. The order and the choice are the viewer's own, kept on the device; the web's side panel keeps its own in
/// the browser (`panelorder.js`), by the same rules.
public struct SectionChoice: Codable, Equatable, Sendable {
    public let id: String
    public let shown: Bool

    public init(id: String, shown: Bool) {
        self.id = id
        self.shown = shown
    }
}

/// A section as the app defines it: its id and whether a viewer who chose nothing sees it.
public struct SectionDefault: Equatable, Sendable {
    public let id: String
    public let shownAtFirst: Bool

    public init(id: String, shownAtFirst: Bool) {
        self.id = id
        self.shownAtFirst = shownAtFirst
    }
}

/// The sections as a viewer who chose nothing has them.
public func defaultChoices(_ defaults: [SectionDefault]) -> [SectionChoice] {
    defaults.map { SectionChoice(id: $0.id, shown: $0.shownAtFirst) }
}

/// The choice kept as `text` (JSON), or nil when there is none or it is not a list of `{ id, shown }`.
public func parseChoices(_ text: String) -> [SectionChoice]? {
    guard !text.isEmpty else { return nil }
    return try? JSONDecoder().decode([SectionChoice].self, from: Data(text.utf8))
}

/// The choice as the text it is kept as.
public func encodeChoices(_ choices: [SectionChoice]) -> String {
    // Encoding an array of two plain fields cannot fail.
    guard let data = try? JSONEncoder().encode(choices) else { preconditionFailure("section choices encode") }
    return String(decoding: data, as: UTF8.self)
}

/// The sections of `defaults` in the viewer's order and with their choice of what shows (`saved`, nil for none). A
/// section the choice does not know comes in after the section before it on the app's list, as the app shows it at
/// first; one the app no longer has is left out.
public func arrangeSections(_ defaults: [SectionDefault], saved: [SectionChoice]?) -> [SectionChoice] {
    guard let saved else { return defaultChoices(defaults) }
    let known: Set<String> = Set(defaults.map(\.id))
    var seen: Set<String> = []
    var arranged: [SectionChoice] = []
    for choice in saved where known.contains(choice.id) && !seen.contains(choice.id) {
        seen.insert(choice.id)
        arranged.append(choice)
    }
    for (index, section) in defaults.enumerated() where !seen.contains(section.id) {
        let before: Int = index == 0 ? -1 : (arranged.firstIndex { $0.id == defaults[index - 1].id } ?? -1)
        arranged.insert(SectionChoice(id: section.id, shown: section.shownAtFirst), at: before + 1)
        seen.insert(section.id)
    }
    return arranged
}

/// `choices` with the section `id` shown or not.
public func withShown(_ choices: [SectionChoice], id: String, shown: Bool) -> [SectionChoice] {
    choices.map { $0.id == id ? SectionChoice(id: id, shown: shown) : $0 }
}

/// `choices` with the rows at `from` moved to stand before the row `to` (a List's move: `to` counts the rows before
/// the move).
public func withMoved(_ choices: [SectionChoice], from: IndexSet, to: Int) -> [SectionChoice] {
    let moving: [SectionChoice] = from.map { choices[$0] }
    let before: Int = from.filter { $0 < to }.count
    var rest: [SectionChoice] = choices.enumerated().filter { !from.contains($0.offset) }.map(\.element)
    rest.insert(contentsOf: moving, at: to - before)
    return rest
}

/// The list a viewer `edited`, with each section of `all` it did not hold (one the list left out, as developer mode
/// does, item 3020) back at its place and with its choice: what the viewer could not see is kept as it was.
public func withLeftOut(_ edited: [SectionChoice], all: [SectionChoice]) -> [SectionChoice] {
    let editedIDs: Set<String> = Set(edited.map(\.id))
    var rest: ArraySlice<SectionChoice> = edited[...]
    var merged: [SectionChoice] = []
    for choice in all {
        if !editedIDs.contains(choice.id) {
            merged.append(choice)
        } else if let next = rest.popFirst() {
            merged.append(next)
        }
    }
    return merged + rest
}
