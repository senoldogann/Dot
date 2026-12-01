import DotEngine
import SwiftUI

/// What a note about the owner is, by its kind (item 2297).
private func aboutKindWord(_ kind: String?) -> String {
    switch kind {
    case "profile": String(localized: "About you", comment: "Memory: a note about who the owner is (kind profile)")
    case "fact": String(localized: "Fact", comment: "Memory: a note of what is so for the owner (kind fact)")
    default: kind ?? ""
    }
}

/// Memory's notes about you (item 2297), under the owner's lines, the phone's side of the web's Memory › What Dot knows
/// about you: the notes of kind `profile`, then `fact`, each the one changed last first. A note a task saved while
/// reading a page is handed to no task until the owner says it is right: **Right** says so in one tap (`POST
/// /api/memories/{id}/vouch`), **Edit** opens the note's editor and **Forget** sends it to the trash.
struct AboutYouNotesSection: View {
    let about: AboutYouNotes
    /// The note whose Right is on its way, if any.
    let deciding: String?
    let right: (MemoryNote) -> Void
    let edit: (MemoryNote) -> Void
    let forget: (MemoryNote) -> Void
    @Environment(\.locale) private var locale: Locale

    var body: some View {
        GroupedSection(
            header: String(localized: "Notes about you", comment: "Memory section: the notes about the owner (item 2297)"),
            footer: String(
                localized: "What tasks saved about who you are, newest first. A note saved from a page Dot read is not handed to tasks until you say it is right.",
                comment: "Memory: what the notes about the owner are")
        ) {
            if about.notes.isEmpty {
                Text(String(localized: "No notes about you yet. Dot saves them as it learns who you are.", comment: "Memory: no notes about the owner"))
                    .textRole(.body).foregroundStyle(Tone.secondary)
                    .frame(maxWidth: .infinity, alignment: .leading).padding(Space.groupedGutter)
            }
            ForEach(about.notes) { note in row(note) }
        }
    }

    private func row(_ note: MemoryNote) -> some View {
        VStack(alignment: .leading, spacing: Space.s) {
            Text(note.content).textRole(.body).foregroundStyle(Tone.text).frame(maxWidth: .infinity, alignment: .leading)
            Text(verbatim: "\(aboutKindWord(note.kind)) · \(Date(timeIntervalSince1970: note.updatedAt).formatted(.relative(presentation: .named).locale(locale)))")
                .textRole(.footnote).foregroundStyle(Tone.secondary)
            if note.tainted {
                HStack(alignment: .firstTextBaseline, spacing: Space.xs) {
                    Symbol(name: "exclamationmark.triangle", context: .status)
                    Text(String(localized: "Saved from a page Dot read — is it right?", comment: "Memory: a note about the owner a task saved while reading a page"))
                        .textRole(.footnote)
                }
                .foregroundStyle(Tone.warn)
                .accessibilityElement(children: .combine)
            }
            ViewThatFits(in: .horizontal) {
                HStack(spacing: Space.s) { buttons(note) }
                VStack(alignment: .leading, spacing: Space.s) { buttons(note) }
            }
            .disabled(deciding == note.id)
        }
        .padding(Space.groupedGutter)
        .accessibilityElement(children: .contain)
        .accessibilityIdentifier("memory.aboutNote")
    }

    @ViewBuilder private func buttons(_ note: MemoryNote) -> some View {
        if note.tainted {
            Button(String(localized: "Right", comment: "Memory: says a note about the owner is right as it stands")) { right(note) }
                .buttonStyle(PrimaryButtonStyle())
                .accessibilityIdentifier("memory.rightNote")
        }
        Button(String(localized: "Edit", comment: "Schedule menu: edit")) { edit(note) }
            .buttonStyle(SecondaryButtonStyle())
        Button(String(localized: "Forget", comment: "Memory: sends a note to the trash")) { forget(note) }
            .buttonStyle(SecondaryButtonStyle())
    }
}
