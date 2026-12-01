import SwiftUI

// The rows the bot work pages list (item 2035): a title with lines under it, and an item with its state.

/// A row of a page: a title, the lines under it (each wraps), and a trailing detail.
struct LinesRow: View {
    let title: String
    let lines: [String]
    let detail: String?

    var body: some View {
        HStack(alignment: .firstTextBaseline, spacing: Space.s) {
            VStack(alignment: .leading, spacing: Space.xxs) {
                Text(title).textRole(.body).foregroundStyle(Tone.text).multilineTextAlignment(.leading)
                ForEach(Array(lines.enumerated()), id: \.offset) { _, line in
                    Text(line).textRole(.footnote).foregroundStyle(Tone.secondary).multilineTextAlignment(.leading)
                }
            }
            Spacer(minLength: Space.s)
            if let detail { Text(detail).textRole(.footnote).foregroundStyle(Tone.secondary) }
        }
        .padding(.horizontal, Space.groupedGutter).padding(.vertical, Space.s)
        .frame(minHeight: lines.isEmpty ? Metric.row : Metric.rowWithDescription, alignment: .leading)
        .accessibilityElement(children: .combine)
    }
}

/// An item of a list (a work order, an objective): its title with its state on the same baseline (under it at the
/// accessibility text sizes), then the lines under it across the whole width, and the chevron centred on the row.
struct StateRow: View {
    let title: String
    let state: String
    let lines: [String]
    @Environment(\.dynamicTypeSize) private var dynamicTypeSize: DynamicTypeSize

    var body: some View {
        HStack(spacing: Space.s) {
            VStack(alignment: .leading, spacing: Space.xxs) {
                if dynamicTypeSize.isAccessibilitySize {
                    Text(title).textRole(.body).foregroundStyle(Tone.text).multilineTextAlignment(.leading)
                    Text(state).textRole(.footnote).foregroundStyle(Tone.secondary).multilineTextAlignment(.leading)
                } else {
                    HStack(alignment: .firstTextBaseline, spacing: Space.s) {
                        Text(title).textRole(.body).foregroundStyle(Tone.text).multilineTextAlignment(.leading)
                        Spacer(minLength: Space.s)
                        Text(state).textRole(.footnote).foregroundStyle(Tone.secondary)
                    }
                }
                ForEach(Array(lines.enumerated()), id: \.offset) { _, line in
                    Text(line).textRole(.footnote).foregroundStyle(Tone.secondary).multilineTextAlignment(.leading)
                        .frame(maxWidth: .infinity, alignment: .leading)
                }
            }
            Symbol(name: "chevron.right", context: .chevron).foregroundStyle(Tone.tertiary)
        }
        .padding(.horizontal, Space.groupedGutter).padding(.vertical, Space.s)
        .frame(minHeight: Metric.rowWithDescription, alignment: .leading)
        .contentShape(Rectangle())
        .accessibilityElement(children: .combine)
    }
}

