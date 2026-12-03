import DotEngine
import SwiftUI

/// The conversation's choice card (item 2457, the owner's screenshots of another assistant, 2026-12-02): a question Dot
/// asked while its run works, with options of which one is picked, stands where it was asked rather than in the dock.
/// Its question and an ✕, its options lettered A, B, C, and under it "Or answer in the chat below". A tap answers at
/// once, while the run goes on; the ✕ dismisses it, and the run is told to pick itself. Answered, it folds to its
/// question and the option chosen, its letter filled; dismissed, to its question and "Skipped". The web draws the same
/// card (choicecard.js).
struct ChoiceCard: View {
    let anchor: AskAnchor
    /// The ask while it waits for its answer; `nil` once it is decided, or while the chat's asks are not read yet.
    let entry: DockEntry?
    let decide: (_ ask: Ask, _ approve: Bool, _ note: String) -> Void
    /// What was picked here while the answer is on its way: an option's label, or "" for a dismissal.
    @State private var picked: String?

    private var ask: Ask? { picked == nil && entry?.phase.answerable == true ? entry?.ask : nil }

    var body: some View {
        VStack(alignment: .leading, spacing: Space.xs) {
            VStack(alignment: .leading, spacing: Space.xxs) {
                HStack(alignment: .top, spacing: Space.xs) {
                    Text(anchor.summary).textRole(.body).fontWeight(.semibold)
                        .foregroundStyle(folded == nil ? Tone.text : Tone.secondary)
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .padding(.top, Space.s)
                    if let ask {
                        Button {
                            picked = ""
                            decide(ask, false, "")
                        } label: {
                            Image(systemName: "xmark").font(.body).foregroundStyle(Tone.secondary)
                                .frame(width: Metric.hit, height: Metric.hit).contentShape(Rectangle())
                        }
                        .buttonStyle(.plain)
                        .accessibilityLabel(String(localized: "Dismiss; Dot picks itself", comment: "Choice card: the ✕ that dismisses Dot's question, so Dot picks an option itself"))
                        .accessibilityIdentifier("choiceCard.dismiss")
                    }
                }
                if let folded {
                    chosen(folded)
                } else {
                    ForEach(Array(anchor.choices.enumerated()), id: \.offset) { index, option in
                        Button {
                            guard let ask else { return }
                            picked = option.label
                            decide(ask, true, option.label)
                        } label: {
                            optionRow(index: index, option: option)
                        }
                        .buttonStyle(.plain)
                        .disabled(ask == nil)
                        .accessibilityIdentifier("choiceCard.option.\(index)")
                    }
                }
            }
            .padding(.leading, Space.m)
            .padding(.trailing, Space.xs)
            .padding(.bottom, Space.xs)
            .background(Tone.card, in: rounded(Radius.bubble))
            .overlay(rounded(Radius.bubble).strokeBorder(Tone.separator, lineWidth: Space.hair))
            if ask != nil {
                Text(String(localized: "Or answer in the chat below", comment: "Choice card: under Dot's question, the owner may write an answer of their own instead"))
                    .textRole(.caption).foregroundStyle(Tone.tertiary).padding(.horizontal, Space.m)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    /// What the card folds to: the label chosen, "" when it was skipped or nobody answered, `nil` while it is open.
    private var folded: String? {
        if let picked { return picked }
        switch anchor.status {
        case "approved": return anchor.note
        case "denied", "expired": return ""
        default: return nil
        }
    }

    private func letter(_ index: Int) -> String {
        String(UnicodeScalar(UInt8(65 + min(index, 25))))
    }

    private func optionRow(index: Int, option: AskOption) -> some View {
        HStack(alignment: .firstTextBaseline, spacing: Space.m) {
            LetterBox(letter: letter(index), filled: false)
            VStack(alignment: .leading, spacing: 2) {
                Text(option.recommended ? String(localized: "\(option.label) (Recommended)", comment: "Ask dock: the option Dot recommends; the argument is its label") : option.label)
                    .textRole(.body).foregroundStyle(Tone.text)
                if !option.detail.isEmpty {
                    Text(option.detail).textRole(.footnote).foregroundStyle(Tone.secondary)
                }
            }
            Spacer(minLength: 0)
        }
        .frame(minHeight: Metric.hit)
        .contentShape(Rectangle())
        .accessibilityElement(children: .combine)
    }

    @ViewBuilder private func chosen(_ label: String) -> some View {
        if label.isEmpty {
            Text(String(localized: "Skipped", comment: "Transcript anchor: a question or hand-off skipped")).textRole(.body).foregroundStyle(Tone.secondary)
                .frame(minHeight: Metric.hit, alignment: .leading)
        } else {
            let at: Int? = anchor.choices.firstIndex { $0.label == label }
            HStack(alignment: .firstTextBaseline, spacing: Space.m) {
                if let at {
                    LetterBox(letter: letter(at), filled: true)
                } else {
                    Image(systemName: "pencil").font(.footnote).foregroundStyle(Tone.secondary).frame(width: 26)
                }
                Text(label).textRole(.body).foregroundStyle(Tone.secondary)
            }
            .frame(minHeight: Metric.hit, alignment: .leading)
            .accessibilityElement(children: .combine)
        }
    }
}

/// An option's letter in its small box; filled once that option was chosen.
private struct LetterBox: View {
    let letter: String
    let filled: Bool

    var body: some View {
        Text(letter).textRole(.caption).fontWeight(.semibold)
            .foregroundStyle(filled ? Tone.ground : Tone.secondary)
            .frame(width: 26, height: 26)
            .background(filled ? Tone.text : Color.clear, in: rounded(6))
            .overlay(rounded(6).strokeBorder(filled ? Tone.text : Tone.separator, lineWidth: Space.hair))
            .accessibilityHidden(true)
    }
}
