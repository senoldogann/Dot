import DotEngine
import SwiftUI

/// The answer as one run of rendered words for the Select text sheet (owner, 2026-12-08): the same blocks the chat
/// draws (`drawnBlocks`), joined into one `AttributedString` so a selection can span paragraphs, and what the chat
/// shows as bold, code, a link or a list's bullet is shown the same, with no markdown marker left in it. A copy of
/// any part is plain words. Pure.
func selectableAnswer(_ markdown: String) -> AttributedString {
    selectableAnswer(blocks: drawnBlocks(markdown))
}

func selectableAnswer(blocks: [DrawnBlock]) -> AttributedString {
    var out: AttributedString = AttributedString()
    var previousWasItem: Bool = false
    for block in blocks {
        var isItem: Bool = false
        var part: AttributedString = AttributedString()
        switch block {
        case .heading(_, let text):
            part = text
            part.inlinePresentationIntent = (part.inlinePresentationIntent ?? []).union(.stronglyEmphasized)
        case .paragraph(let text):
            part = text
        case .listItem(let depth, let number, let text):
            isItem = true
            let marker: String = number.map { "\($0)." } ?? "•"
            part = AttributedString(String(repeating: "    ", count: depth) + marker + " ") + text
        case .code(_, let text):
            part = AttributedString(text)
            part.inlinePresentationIntent = .code
        case .table(let header, let rows, _):
            var lines: [AttributedString] = [joinedCells(header, bold: true)]
            lines += rows.map { joinedCells($0, bold: false) }
            part = join(lines, with: "\n")
        case .quote(let text):
            part = text
            part.inlinePresentationIntent = (part.inlinePresentationIntent ?? []).union(.emphasized)
        case .rule:
            continue
        }
        if !out.characters.isEmpty { out.append(AttributedString(isItem && previousWasItem ? "\n" : "\n\n")) }
        out.append(part)
        previousWasItem = isItem
    }
    return out
}

private func joinedCells(_ cells: [AttributedString], bold: Bool) -> AttributedString {
    var row: AttributedString = join(cells, with: "  |  ")
    if bold { row.inlinePresentationIntent = (row.inlinePresentationIntent ?? []).union(.stronglyEmphasized) }
    return row
}

private func join(_ parts: [AttributedString], with separator: String) -> AttributedString {
    var out: AttributedString = AttributedString()
    for (index, part) in parts.enumerated() {
        if index > 0 { out.append(AttributedString(separator)) }
        out.append(part)
    }
    return out
}

/// The Select text sheet's body for an answer: its words as the chat draws them, every part selectable; a link is
/// shown as a link and left unopened, so a tap in the sheet only selects.
struct SelectableAnswer: View {
    let markdown: String

    var body: some View {
        ScrollView {
            Text(selectableAnswer(markdown)).textRole(.body).foregroundStyle(Tone.text).tint(Tone.text).textSelection(.enabled)
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(Space.gutter)
        }
        .environment(\.openURL, OpenURLAction { _ in .handled })
    }
}
