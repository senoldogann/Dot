import DotEngine
import SwiftUI

/// How a helper run stands (plan §18), from the engine's `HelperPhase`: every helper row says it with these words and
/// inks.
typealias HelperState = HelperPhase

extension HelperPhase {
    var word: String {
        switch self {
        case .working: String(localized: "Working", comment: "Status word: a run is at work")
        case .waitingOnYou:
            String(localized: "Waiting on you", comment: "Status word: a chat waits for the owner's approval or answer")
        case .stopping: String(localized: "Stopping…", comment: "Helper state: the owner pressed Stop, the helper has not ended yet")
        case .done: String(localized: "Done", comment: "Status word: the run finished")
        case .failed: String(localized: "Failed", comment: "Status word: the run failed")
        case .stopped: String(localized: "Stopped", comment: "Helper state: the helper ended because the owner stopped it")
        }
    }

    var tone: StatusTone {
        switch self {
        case .working, .stopping: .neutral
        case .waitingOnYou: .warn
        case .failed: .failure
        case .done, .stopped: .quiet
        }
    }
}

/// One helper as every helper row draws it (owner 2026-11-28: the in-chat group, This chat › Helpers and the Agents
/// sheet are one row): its facts, its engine in words ("OpenCode Go · DeepSeek V4.1 Flash · High") and, where the
/// row shows it, what it does now as a quiet third line.
struct HelperRowLine: Identifiable, Equatable, Sendable {
    let facts: HelperRowFacts
    let engine: String
    /// What it does now in plain words ("Browser snapshot", "Waiting for a helper"); `nil` where the row shows no step.
    let doing: String?

    var id: String { facts.id }
}

/// "Provider · model · level" in words: the provider's and the level's names, the model's label. Pure.
func engineWords(_ facts: HelperRowFacts) -> String {
    [providerTitle(facts.provider), facts.modelLabel, facts.effort.map(effortTitle)].compactMap { $0 }.filter { !$0.isEmpty }
        .joined(separator: " · ")
}

/// The row of `facts` with no step line (the in-chat group and This chat, the owner's reference). Pure.
func helperRowLine(_ facts: HelperRowFacts) -> HelperRowLine {
    HelperRowLine(facts: facts, engine: engineWords(facts), doing: nil)
}

/// The row of `facts` with what it does now as its third line (the Agents sheet): its step, "Starting…" before its
/// first, none once it ended. Pure.
func helperRowLineWithStep(_ facts: HelperRowFacts) -> HelperRowLine {
    let doing: String? = facts.step.map { stepWords(tool: $0.tool, target: $0.target) } ?? (facts.phase.isLive ? ChatStatus.starting.word : nil)
    return HelperRowLine(facts: facts, engine: engineWords(facts), doing: doing)
}

/// The elapsed time of a run in the app's one duration shape ("41 dk 15 sn", §19).
func elapsedWords(from start: Date, to end: Date) -> String {
    durationWords(Int(end.timeIntervalSince(start)), locale: .current)
}

/// The one helper row (the owner's reference of 2026-11-28, the in-chat group): a dot in its state's ink, the title on
/// one line, "· Working" in that ink, a live tabular clock and a chevron that opens its chat; under them, in grey, its
/// provider's mark and its engine; where given, what it does now in the same grey. A row that can stop its helper
/// (`stop`, the Agents sheet) ends in a Stop glyph of the row's scale in the secondary ink, a 44 pt target, as the
/// app's other stops are drawn (no filled red square). At the accessibility sizes the title takes three lines and the
/// clock its own.
struct HelperRowView: View {
    let line: HelperRowLine
    let open: () -> Void
    /// `nil`: the row cannot stop its helper.
    let stop: (() -> Void)?
    @Environment(\.dynamicTypeSize) private var dynamicTypeSize: DynamicTypeSize
    @ScaledMetric(relativeTo: .caption) private var mark: CGFloat = 13

    var body: some View {
        let facts: HelperRowFacts = line.facts
        let large: Bool = dynamicTypeSize.isAccessibilitySize
        HStack(spacing: Space.xs) {
            Button(action: open) {
                HStack(alignment: .firstTextBaseline, spacing: Space.xs) {
                    Circle().fill(helperInk(facts.phase)).frame(width: 7, height: 7)
                        .alignmentGuide(.firstTextBaseline) { $0[VerticalAlignment.center] + 4 }
                    VStack(alignment: .leading, spacing: Space.xxs) {
                        HStack(alignment: .firstTextBaseline, spacing: Space.xxs) {
                            Text(facts.title).textRole(.footnote).foregroundStyle(Tone.text)
                                .lineLimit(large ? 3 : 1).truncationMode(.tail)
                                .layoutPriority(0)
                            Text("· " + facts.phase.word).textRole(.footnote).foregroundStyle(helperInk(facts.phase))
                                .lineLimit(1).fixedSize().layoutPriority(1)
                        }
                        HStack(alignment: .center, spacing: Space.xxs) {
                            Image(providerMarkAsset(facts.provider)).resizable().renderingMode(.template).scaledToFit()
                                .frame(width: mark, height: mark).foregroundStyle(Tone.tertiary)
                            Text(line.engine).textRole(.label).foregroundStyle(Tone.tertiary).lineLimit(large ? 2 : 1)
                        }
                        if let doing = line.doing {
                            Text(doing).textRole(.label).foregroundStyle(Tone.tertiary).lineLimit(large ? 3 : 1).truncationMode(.tail)
                        }
                        if large { HelperClock(start: facts.startedAt, end: facts.endedAt) }
                    }
                    Spacer(minLength: Space.xs)
                    if !large { HelperClock(start: facts.startedAt, end: facts.endedAt) }
                    Symbol(name: "chevron.right", context: .chevron).foregroundStyle(Tone.glyph)
                }
                .padding(.vertical, Space.s)
                .frame(minHeight: Metric.hit)
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .accessibilityElement(children: .ignore)
            .accessibilityLabel([facts.title, facts.phase.word, line.doing, line.engine].compactMap { $0 }.filter { !$0.isEmpty }.joined(separator: ", "))
            .accessibilityHint(String(localized: "Opens the helper's chat", comment: "VoiceOver hint of a helper row"))
            .accessibilityAddTraits(.isButton)
            .accessibilityIdentifier("helper.row")
            if let stop, facts.phase.isLive {
                Button(action: stop) {
                    Symbol(name: "stop.circle", context: .row).foregroundStyle(Tone.secondary)
                        .frame(width: Metric.hit, height: Metric.hit)
                        .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .accessibilityLabel(String(localized: "Stop \(facts.title)", comment: "VoiceOver: the Stop button of a helper row; the argument is the helper's title"))
                .accessibilityIdentifier("helper.stop")
            }
        }
    }
}

/// What still works for a chat after its run ended (plan §18): helpers released by a wait, background commands, loops.
enum BackgroundKind: Equatable, Sendable {
    case subagent
    case command
    case loop

    var word: String {
        switch self {
        case .subagent: String(localized: "Helper", comment: "Background work kind: a helper agent")
        case .command: String(localized: "Command", comment: "Background work kind: a shell command still running")
        case .loop: String(localized: "Loop", comment: "Background work kind: a repeating task of the chat")
        }
    }

    var symbol: String {
        switch self {
        case .subagent: "person.2"
        case .command: "terminal"
        case .loop: "arrow.triangle.2.circlepath"
        }
    }
}

struct BackgroundWork: Identifiable, Equatable, Sendable {
    let id: String
    let title: String
    let kind: BackgroundKind
}

/// One item of the background work sheet: icon, title, kind, chevron.
struct BackgroundWorkRow: View {
    let work: BackgroundWork
    let open: () -> Void

    var body: some View {
        Button(action: open) {
            HStack(spacing: Space.s) {
                Symbol(name: work.kind.symbol, context: .row).foregroundStyle(Tone.secondary).frame(width: Metric.iconSlot)
                VStack(alignment: .leading, spacing: 2) {
                    Text(work.title).textRole(.footnote).fontWeight(.medium).foregroundStyle(Tone.text)
                    Text(work.kind.word).textRole(.label).foregroundStyle(Tone.tertiary)
                }
                Spacer(minLength: Space.xs)
                Symbol(name: "chevron.right", context: .chevron).foregroundStyle(Tone.glyph)
            }
            .padding(.vertical, Space.s)
            .frame(minHeight: Metric.hit)
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .accessibilityElement(children: .ignore)
        .accessibilityLabel([work.title, work.kind.word].joined(separator: ", "))
        .accessibilityAddTraits(.isButton)
    }
}

/// The agents sheet of the gallery: the sample helpers, each stoppable; a Stop shows "Stopping…" at once.
struct AgentsSheet: View {
    let helpers: [HelperView]
    let close: () -> Void
    @State private var stopsAsked: Set<String> = []

    var body: some View {
        List {
            ForEach(helpers, id: \.runId) { helper in
                HelperRowView(
                    line: helperRowLineWithStep(helperRowFacts(helper, stopsAsked: stopsAsked, models: [])), open: {},
                    stop: { stopsAsked.insert(helper.runId) })
                    .listRowBackground(Color.clear)
                    .listRowSeparatorTint(Tone.separator)
                    .listRowInsets(EdgeInsets(top: 0, leading: Space.l, bottom: 0, trailing: Space.l))
            }
        }
        .listStyle(.plain)
        .inspectorSheet(title: String(localized: "Agents", comment: "Title of the sheet of a chat's helpers"), close: close)
    }
}

/// The background work sheet of a chat.
struct BackgroundWorkSheet: View {
    let items: [BackgroundWork]
    let close: () -> Void

    var body: some View {
        List {
            ForEach(items) { work in
                BackgroundWorkRow(work: work, open: {})
                    .listRowBackground(Color.clear)
                    .listRowSeparatorTint(Tone.separator)
                    .listRowInsets(EdgeInsets(top: 0, leading: Space.l, bottom: 0, trailing: Space.l))
            }
        }
        .listStyle(.plain)
        .inspectorSheet(
            title: String(localized: "Background work", comment: "Title of the sheet of what still works for a chat"),
            close: close)
    }
}
