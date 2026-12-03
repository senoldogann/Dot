import DotEngine
import SwiftUI
import UIKit

// The work log of a chat (wave N2, plan §4.1): one-line tool rows, the fold of a finished stretch, the plan as a
// checklist, the helpers as one group, the asks left in place, how a run ended, and Dot's notes.

extension EnvironmentValues {
    /// Told when the owner opens or closes a row of the work log (a step, a thought, a fold): the transcript stops
    /// following new words, so that the row they act on stays where it is. Left to follow, the end of the page chased the
    /// growing row with a scroll on every frame of its animation, and the animation stuttered.
    @Entry var disclosureToggled: @MainActor () -> Void = {}
}

/// What the transcript stacks: one item, or consecutive steps (tool calls and the model's thinking) drawn as one tight
/// block (the reference's 28 pt pitch, §19: no gap between the rows of a stretch of work; item 1769: a thought is a row
/// of the stretch, not a block of its own).
enum TranscriptBlock: Identifiable {
    case item(TranscriptItem)
    case steps([TranscriptItem])

    var id: String {
        switch self {
        case .item(let item): item.id
        case .steps(let rows): "steps:" + (rows.first?.id ?? "")
        }
    }

    static func of(_ items: [TranscriptItem]) -> [TranscriptBlock] {
        var blocks: [TranscriptBlock] = []
        for item in items {
            if isStep(item) {
                if case .steps(let run)? = blocks.last {
                    blocks[blocks.count - 1] = .steps(run + [item])
                } else {
                    blocks.append(.steps([item]))
                }
            } else {
                blocks.append(.item(item))
            }
        }
        return blocks
    }

    private static func isStep(_ item: TranscriptItem) -> Bool {
        switch item {
        case .tool, .thought: true
        default: false
        }
    }
}

/// One line of a stretch of steps: a step, or consecutive tool calls said as one "Ran 3 commands and read 2 files" (items
/// 1769 and 1909, after another coding agent's work log).
enum StepGroup: Identifiable, Equatable {
    case row(TranscriptItem)
    case tools([ToolEntry])

    var id: String {
        switch self {
        case .row(let item): item.id
        case .tools(let entries): "tools:" + (entries.first?.id ?? "")
        }
    }

    /// The lines of `rows`: two or more consecutive tool calls that all ended well become one line; a call at work or
    /// one that failed stands alone, so neither is hidden in a fold. Pure.
    static func of(_ rows: [TranscriptItem]) -> [StepGroup] {
        var groups: [StepGroup] = []
        var run: [ToolEntry] = []
        func flush() {
            if run.count >= 2 { groups.append(.tools(run)) } else { groups.append(contentsOf: run.map { .row(.tool($0)) }) }
            run = []
        }
        for row in rows {
            if case .tool(let entry) = row, entry.state == .done {
                run.append(entry)
            } else {
                flush()
                groups.append(.row(row))
            }
        }
        flush()
        return groups
    }
}

/// A stretch of steps, no gap between them.
struct StepRun: View {
    let rows: [TranscriptItem]

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            ForEach(StepGroup.of(rows)) { group in
                switch group {
                case .tools(let entries): ToolGroupRow(entries: entries).id(group.id)
                case .row(.tool(let entry)): WorkToolRow(entry: entry).id(entry.id)
                case .row(.thought(let id, let text, let live)): ThoughtRow(text: text, live: live).id(id)
                case .row: EmptyView()
                }
            }
        }
    }
}

/// Consecutive tool calls that ended well as one quiet line in plain words, "Ran 3 commands and read 2 files", with the
/// terminal's symbol when all are commands and a hammer otherwise; a tap opens each of them as its own row (item 1909).
struct ToolGroupRow: View {
    let entries: [ToolEntry]
    @State private var open: Bool = false
    @Environment(\.accessibilityReduceMotion) private var reduceMotion: Bool
    @Environment(\.locale) private var locale: Locale
    @Environment(\.disclosureToggled) private var disclosureToggled: @MainActor () -> Void

    var body: some View {
        let words: String = toolGroupWords(entries, locale: locale)
        VStack(alignment: .leading, spacing: 0) {
            Button {
                disclosureToggled()
                open.toggle()
            } label: {
                HStack(spacing: Space.xs) {
                    Symbol(name: entries.allSatisfy { $0.kind == .command } ? toolSymbol(.command) : "hammer", context: .tool)
                        .foregroundStyle(Tone.secondary).frame(width: Metric.iconSlot)
                    Text(words).textRole(.footnote).foregroundStyle(Tone.secondary).lineLimit(1)
                    Spacer(minLength: Space.xs)
                    Symbol(name: "chevron.down", context: .status).foregroundStyle(Tone.glyph).rotationEffect(.degrees(open ? 180 : 0))
                }
                .frame(minHeight: Metric.toolRow)
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .haptic(.selection, trigger: open)
            .accessibilityLabel(words)
            .accessibilityIdentifier("tools.group")
            .accessibilityValue(open ? String(localized: "Expanded", comment: "VoiceOver value of an open disclosure") : String(localized: "Collapsed", comment: "VoiceOver value of a closed disclosure"))
            .accessibilityHint(open ? String(localized: "Hides the steps", comment: "VoiceOver hint of an open work-log group") : String(localized: "Shows the steps", comment: "VoiceOver hint of a closed work-log group"))
            if open {
                VStack(alignment: .leading, spacing: 0) {
                    ForEach(entries, id: \.id) { entry in WorkToolRow(entry: entry) }
                }
                .padding(.leading, Space.xs)
                .transition(.opacity)
            }
        }
        .animation(motionAnimation(.disclosure, reduceMotion: reduceMotion), value: open)
    }
}

/// A tool call as one quiet 28 pt line (§19): a shimmer while it runs, a red ✕ when it failed; a tap opens what it was
/// asked and what it said (monospaced, scrolling past 210 pt) with its screenshots; a long press copies both.
struct WorkToolRow: View {
    let entry: ToolEntry
    @AppStorage(PrefKey.terminalFontSize) private var terminalSize: Double = 0
    @State private var open: Bool = false
    @Environment(\.accessibilityReduceMotion) private var reduceMotion: Bool
    @Environment(\.dynamicTypeSize) private var dynamicTypeSize: DynamicTypeSize
    @Environment(\.disclosureToggled) private var disclosureToggled: @MainActor () -> Void

    private var detail: String {
        [entry.args, entry.output].filter { !$0.isEmpty }.joined(separator: "\n\n")
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            Button {
                disclosureToggled()
                open.toggle()
            } label: {
                HStack(spacing: Space.xs) {
                    line
                    Spacer(minLength: Space.xs)
                    if entry.state == .failed {
                        Symbol(name: "xmark", context: .status).foregroundStyle(Tone.failure)
                    } else if entry.state == .steered {
                        // Dot's rule sent the call another way (item 2452): no failure, so no red mark.
                        Symbol(name: "arrow.turn.up.right", context: .status).foregroundStyle(Tone.tertiary)
                    }
                    if !detail.isEmpty || !entry.images.isEmpty {
                        Symbol(name: "chevron.down", context: .status).foregroundStyle(Tone.glyph)
                            .rotationEffect(.degrees(open ? 180 : 0))
                    }
                }
                .frame(minHeight: Metric.toolRow)
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .haptic(.selection, trigger: open)
            .contextMenu {
                Button(String(localized: "Copy", comment: "Context menu of a tool call: copies its line and detail"), systemImage: "doc.on.doc") {
                    UIPasteboard.general.string = [toolLine(entry), detail].filter { !$0.isEmpty }.joined(separator: "\n")
                }
            }
            .modifier(ToggleMeter(open: open, kind: OutputBox.isLong(detail) ? "long" : "short"))
            .accessibilityLabel(accessibilityWords)
            .accessibilityValue(open ? String(localized: "Expanded", comment: "VoiceOver value of an open disclosure") : String(localized: "Collapsed", comment: "VoiceOver value of a closed disclosure"))
            if !entry.images.isEmpty, !open {
                screenshots.padding(.leading, Metric.iconSlot + Space.xs).padding(.bottom, Space.xxs)
            }
            if open {
                VStack(alignment: .leading, spacing: Space.xs) {
                    if !detail.isEmpty {
                        OutputBox(text: detail, role: .code, points: terminalSize, ink: Tone.secondary, anchorsAtEnd: false)
                    }
                    if !entry.images.isEmpty { screenshots }
                }
                .padding(.leading, Metric.iconSlot + Space.xs)
                .padding(.bottom, Space.xs)
                .transition(.opacity)
            }
        }
        .animation(motionAnimation(.disclosure, reduceMotion: reduceMotion), value: open)
    }

    @ViewBuilder private var line: some View {
        let content: some View = HStack(spacing: Space.xs) {
            Group {
                if isDotTool(entry) { DotMark() } else { Symbol(name: toolSymbol(entry.kind), context: .tool) }
            }
            .frame(width: Metric.iconSlot)
            Text(toolLine(entry)).textRole(.footnote).lineLimit(dynamicTypeSize.isAccessibilitySize ? 4 : 1)
                // A path keeps its file name at the end; words keep their start.
                .truncationMode(entry.kind == .read || entry.kind == .edit || entry.kind == .web ? .middle : .tail)
        }
        if entry.state == .running { content.modifier(Shimmer()) } else { content.foregroundStyle(Tone.secondary) }
    }

    private var screenshots: some View {
        ScrollView(.horizontal) {
            HStack(spacing: Space.xs) {
                ForEach(entry.images, id: \.self) { name in
                    DaemonImageThumb(name: name, label: String(localized: "Screenshot", comment: "VoiceOver: a screenshot a tool step returned"))
                }
            }
        }
        .scrollIndicators(.hidden)
    }

    private var accessibilityWords: String {
        let words: String = toolLine(entry)
        switch entry.state {
        case .running: return String(localized: "\(words), running", comment: "VoiceOver: a tool call at work; the argument is its line")
        case .done: return words
        case .failed: return String(localized: "\(words), failed", comment: "VoiceOver: a tool call that failed; the argument is its line")
        case .steered: return String(localized: "\(words), redirected", comment: "VoiceOver: a tool call Dot's rule sent another way; the argument is its line")
        }
    }
}

/// A picture a tool returned (a screenshot, or one the run made), loaded over the phone's key once it shows; a tap shows
/// it whole. `label` is what VoiceOver and the whole picture's sheet call it.
struct DaemonImageThumb: View {
    let name: String
    let label: String
    @Environment(AppModel.self) private var model: AppModel
    @State private var image: UIImage?
    @State private var whole: Bool = false

    var body: some View {
        Button {
            whole = image != nil
        } label: {
            Group {
                if let image {
                    Image(uiImage: image).resizable().scaledToFill()
                } else {
                    Tone.nested.overlay { ProgressView().controlSize(.small) }
                }
            }
            .frame(width: 120, height: 76)
            .clipShape(rounded(Radius.inner))
        }
        .buttonStyle(.plain)
        .accessibilityLabel(label)
        .task(id: name) { image = await model.image(named: name) }
        .sheet(isPresented: $whole) {
            if let image {
                ZoomableImage(image: image, label: label)
                    .ignoresSafeArea(edges: .bottom)
                    .inspectorSheet(title: label, close: { whole = false })
            }
        }
    }
}

/// A finished stretch of work as one 44 pt line (plan §4.1): "Worked for 2 dk 14 sn · read 3 files, ran 2 commands";
/// a stretch with a failed step is drawn open.
struct WorkFoldView: View {
    let fold: WorkFold
    let row: (TranscriptItem) -> AnyView
    @State private var open: Bool
    @Environment(\.accessibilityReduceMotion) private var reduceMotion: Bool
    @Environment(\.locale) private var locale: Locale
    @Environment(\.disclosureToggled) private var disclosureToggled: @MainActor () -> Void

    init(fold: WorkFold, row: @escaping (TranscriptItem) -> AnyView) {
        self.fold = fold
        self.row = row
        _open = State(initialValue: fold.startsOpen)
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 1) {
            Button {
                disclosureToggled()
                open.toggle()
            } label: {
                HStack(spacing: Space.xs) {
                    Text(foldWords(fold, locale: locale)).textRole(.footnote).foregroundStyle(Tone.secondary).tabularNumbers()
                        .multilineTextAlignment(.leading)
                    Symbol(name: "chevron.right", context: .status).foregroundStyle(Tone.glyph).rotationEffect(.degrees(open ? 90 : 0))
                    Spacer(minLength: 0)
                }
                .frame(minHeight: Metric.hit)
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .haptic(.selection, trigger: open)
            .accessibilityLabel(foldWords(fold, locale: locale))
            .accessibilityValue(open ? String(localized: "Expanded", comment: "VoiceOver value of an open disclosure") : String(localized: "Collapsed", comment: "VoiceOver value of a closed disclosure"))
            .accessibilityHint(open ? String(localized: "Hides the steps", comment: "VoiceOver hint of an open work-log group") : String(localized: "Shows the steps", comment: "VoiceOver hint of a closed work-log group"))
            if open {
                VStack(alignment: .leading, spacing: Space.xs) {
                    ForEach(TranscriptBlock.of(fold.items)) { block in
                        switch block {
                        case .item(let item): row(item)
                        case .steps(let rows): StepRun(rows: rows)
                        }
                    }
                }
                .padding(.leading, Space.xs)
                .transition(.opacity)
            }
        }
        .animation(motionAnimation(.disclosure, reduceMotion: reduceMotion), value: open)
    }
}

/// How far a run's plan got, for the plan chip beside the working capsule (item 1880).
struct PlanProgress: Equatable, Sendable {
    let done: Int
    let total: Int

    init(steps: [PlanStep]) {
        done = steps.filter { $0.status == "done" }.count
        total = steps.count
    }

    init(done: Int, total: Int) {
        self.done = done
        self.total = total
    }
}

/// An ask left where it was asked: a quiet line with what was decided and by whom (amber while it waits).
struct AskAnchorRow: View {
    let anchor: AskAnchor

    var body: some View {
        HStack(alignment: .firstTextBaseline, spacing: Space.xs) {
            Image(systemName: glyph).font(.system(.footnote, weight: .medium)).foregroundStyle(anchor.status == "pending" ? Tone.warn : Tone.tertiary)
                .frame(width: Metric.iconSlot).accessibilityHidden(true)
            Text(anchorWords(anchor)).textRole(.footnote).foregroundStyle(anchor.status == "pending" ? Tone.warn : Tone.secondary).lineLimit(3)
        }
        .frame(minHeight: Metric.toolRow)
        .accessibilityElement(children: .combine)
    }

    private var glyph: String {
        switch anchor.severity {
        case "question": "questionmark.bubble"
        case "secret": "key"
        case "handoff": "hand.raised"
        default: "checkmark.shield"
        }
    }
}

/// Dot's note (a helper's report among them): Dot's own row, its face and the words, not the owner's bubble.
struct DotNoteRow: View {
    let text: String

    var body: some View {
        HStack(alignment: .top, spacing: Space.xs) {
            DotFace(size: 18).padding(.top, 2)
            Text(text).textRole(.footnote).foregroundStyle(Tone.secondary).textSelection(.enabled)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .accessibilityElement(children: .combine)
        .accessibilityLabel(String(localized: "Dot's note: \(text)", comment: "VoiceOver: a note of Dot's in the chat; the argument is its words"))
    }
}

/// A helper's report (item 2329): one line, "A helper reported back", under Dot's face; a tap opens the report as the
/// helper wrote it. Folded at first, as a step is: the report is for the run that asked, and the answer that follows it
/// says what came of it.
struct HelperReportRow: View {
    let text: String
    @Environment(\.disclosureToggled) private var disclosureToggled: @MainActor () -> Void
    @State private var open: Bool = false

    var body: some View {
        VStack(alignment: .leading, spacing: Space.xs) {
            Button {
                open.toggle()
                disclosureToggled()
            } label: {
                HStack(spacing: Space.xs) {
                    DotFace(size: 18)
                    Text(String(localized: "A helper reported back", comment: "Chat: a helper that worked in the background brought its report; tap to read it"))
                        .textRole(.footnote).foregroundStyle(Tone.secondary)
                    Spacer(minLength: Space.xs)
                    Symbol(name: open ? "chevron.up" : "chevron.down", context: .chevron).foregroundStyle(Tone.glyph)
                }
                .frame(minHeight: Metric.hit)
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .accessibilityAddTraits(.isButton)
            .accessibilityValue(open ? String(localized: "Open", comment: "VoiceOver: a folded row is open") : String(localized: "Folded", comment: "VoiceOver: a folded row is closed"))
            if open {
                AnswerBody(markdown: text, writing: false)
                    .padding(.leading, 18 + Space.xs)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}

/// A work order that came back to the run that gave it (item 2451): one folded line under Dot's face, who worked on it,
/// its title and how it ended ("Research Desk finished: …  · waits for review"); a tap opens the agent's own words. Words
/// third parties could author (`tainted`) show as plain text, never as Markdown.
struct WorkReportRow: View {
    let report: WorkReport
    @Environment(\.disclosureToggled) private var disclosureToggled: @MainActor () -> Void
    @State private var open: Bool = false

    var body: some View {
        VStack(alignment: .leading, spacing: Space.xs) {
            Button {
                open.toggle()
                disclosureToggled()
            } label: {
                HStack(alignment: .firstTextBaseline, spacing: Space.xs) {
                    DotFace(size: 18)
                    Text(workReportHead(report)).textRole(.footnote).foregroundStyle(Tone.secondary).lineLimit(2).multilineTextAlignment(.leading)
                    Spacer(minLength: Space.xs)
                    Symbol(name: open ? "chevron.up" : "chevron.down", context: .chevron).foregroundStyle(Tone.glyph)
                }
                .frame(minHeight: Metric.hit)
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .accessibilityAddTraits(.isButton)
            .accessibilityValue(open ? String(localized: "Open", comment: "VoiceOver: a folded row is open") : String(localized: "Folded", comment: "VoiceOver: a folded row is closed"))
            if open {
                Group {
                    if report.tainted {
                        Text(verbatim: report.report).textRole(.body).foregroundStyle(Tone.text).textSelection(.enabled)
                    } else {
                        AnswerBody(markdown: report.report, writing: false)
                    }
                }
                .padding(.leading, 18 + Space.xs)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}

/// The folded line of a work order that came back (item 2451), the web's `workReportHead`: the agent, the order's title and
/// how its attempt ended, then that it waits for the lead's review.
func workReportHead(_ report: WorkReport) -> String {
    let agent: String = report.agent
    let title: String = shortTitle(report.orderTitle)
    let ended: String =
        switch report.endedAs {
        case "done": String(localized: "\(agent) finished: \(title)", comment: "Chat: a work order came back done; the arguments are the agent and the order's title")
        case "failed": String(localized: "\(agent) failed: \(title)", comment: "Chat: a work order came back failed; the arguments are the agent and the order's title")
        case "cancelled": String(localized: "\(agent) was stopped: \(title)", comment: "Chat: a work order's attempt was stopped; the arguments are the agent and the order's title")
        case "handed_back": String(localized: "\(agent) handed back: \(title)", comment: "Chat: an agent handed a work order back unfinished; the arguments are the agent and the order's title")
        default: String(localized: "\(agent) is stuck: \(title)", comment: "Chat: a work order's run never started, was lost or ran past its time; the arguments are the agent and the order's title")
        }
    return String(localized: "\(ended) · waits for review", comment: "Chat: a work order that came back waits for the lead's review; the argument is how it ended")
}

/// The line of a run whose model could not answer (item 2317, the web's `timeline.modelSwitched`): the model chosen, why,
/// and the one Dot went on with, so that the chat never names the model chosen while another does the work.
func modelSwitchWords(from: String, to: String, reason: String) -> String {
    let why: String = modelSwitchReason(reason)
    return why.isEmpty
        ? String(localized: "\(from) cannot answer; Dot goes on with \(to)", comment: "Chat: the run's model could not answer and Dot switched; the arguments are the two models")
        : String(
            localized: "\(from) cannot answer (\(why)); Dot goes on with \(to)",
            comment: "Chat: the run's model could not answer and Dot switched; the arguments are the model chosen, why, and the model now used")
}

/// Why the run's model was replaced, in the app's language: the reasons the daemon's loop moves a run to a standby model
/// for (`agent/loop.py` `_cannot_answer`); another reason as the daemon says it.
func modelSwitchReason(_ reason: String) -> String {
    switch reason {
    case "quota exhausted": String(localized: "its quota is used up", comment: "Why a model cannot answer: the provider's quota is spent (add credit there)")
    case "out of credits": String(localized: "its credits are spent", comment: "Why a model cannot answer: the account's credits are spent")
    case "usage window spent": String(localized: "the plan's usage window is spent", comment: "Why a model cannot answer: the plan's usage window is used up until it resets")
    case "rate limited": String(localized: "too many requests", comment: "Why a model cannot answer: the provider's rate limit")
    case "its replies stayed empty": String(localized: "its replies stayed empty", comment: "Why a model was replaced: it answered with nothing")
    case "its service's content filter stopped the reply":
        String(localized: "its service's content filter stopped the reply", comment: "Why a model was replaced: the provider's filter blocked the reply")
    case "it declined the task": String(localized: "it declined the task", comment: "Why a model was replaced: it refused the task")
    default: reason
    }
}

/// What one of the owner's bots answered for its part (item 2250, as the web draws it, item 668): folded to one line,
/// "Message from <bot>" under its face (item 733: the lead's answer keeps the conversation); a tap opens its words. Its
/// name and face are the agents' list's; a bot deleted since is "A bot".
struct AgentSaidRow: View {
    let agentId: String
    let text: String
    @Environment(AppModel.self) private var model: AppModel
    @Environment(\.disclosureToggled) private var disclosureToggled: @MainActor () -> Void
    @Environment(\.accessibilityReduceMotion) private var reduceMotion: Bool
    @State private var open: Bool = false

    private var record: AgentRecord? { model.agents.first { $0.record.id == agentId }?.record }
    private var name: String { record?.name ?? String(localized: "A bot", comment: "A bot's message in a chat when the bot is no longer listed (item 2250)") }

    var body: some View {
        VStack(alignment: .leading, spacing: Space.xs) {
            Button {
                disclosureToggled()
                open.toggle()
            } label: {
                HStack(spacing: Space.xs) {
                    BotFace(id: agentId, look: record?.look, size: 18).frame(width: Metric.iconSlot).accessibilityHidden(true)
                    Text(String(localized: "Message from \(name)", comment: "A bot's answer in the chat that handed it its part, folded; the argument is the bot's name (item 2250)"))
                        .textRole(.footnote).fontWeight(.medium).foregroundStyle(Tone.secondary).lineLimit(1)
                    Spacer(minLength: Space.xs)
                    Symbol(name: "chevron.down", context: .status).foregroundStyle(Tone.glyph).rotationEffect(.degrees(open ? 180 : 0))
                }
                .frame(minHeight: Metric.toolRow)
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .accessibilityValue(open ? String(localized: "Expanded", comment: "VoiceOver value of an open disclosure") : String(localized: "Collapsed", comment: "VoiceOver value of a closed disclosure"))
            .accessibilityIdentifier("agentSaid.row")
            if open {
                AnswerBody(markdown: text, writing: false)
                    .padding(.leading, Metric.iconSlot + Space.xs)
                    .textSelection(.enabled)
                    .transition(.opacity)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .animation(motionAnimation(.disclosure, reduceMotion: reduceMotion), value: open)
    }
}

/// The line a run's `scope_add` leaves in the chat (item 2215): the program and the hosts it added, and Remove, which
/// takes them back out of the program's scope; the line then says Removed (or Already removed, when nothing was left).
struct ScopeAddedRow: View {
    let scope: AddedScope
    @Environment(AppModel.self) private var model: AppModel
    @State private var state: RemoveState = .idle

    enum RemoveState: Equatable {
        case idle
        case removing
        case removed(any: Bool)
        case failed(String)
    }

    var body: some View {
        HStack(alignment: .firstTextBaseline, spacing: Space.xs) {
            Image(systemName: "checkmark.shield").foregroundStyle(Tone.secondary).accessibilityHidden(true)
            VStack(alignment: .leading, spacing: Space.xxs) {
                Text(String(localized: "Scope added: \(scope.program)", comment: "Chat: a task added hosts to a bug bounty program's scope; the argument is the program"))
                    .textRole(.footnote).foregroundStyle(Tone.text)
                Text(scope.hosts.joined(separator: ", ")).textRole(.footnote).foregroundStyle(Tone.secondary).textSelection(.enabled)
                if case .failed(let words) = state { Text(words).textRole(.footnote).foregroundStyle(Tone.failure) }
            }
            Spacer(minLength: Space.xs)
            switch state {
            case .removed(let any):
                Text(any
                    ? String(localized: "Removed", comment: "Chat: the scope line after Remove took its hosts out")
                    : String(localized: "Already removed", comment: "Chat: the scope line after Remove found nothing left to take out"))
                    .textRole(.footnote).foregroundStyle(Tone.secondary)
            default:
                Button(String(localized: "Remove", comment: "Chat: takes the hosts a task added back out of the program's scope")) { Task { await remove() } }
                    .buttonStyle(SecondaryButtonStyle())
                    .disabled(state == .removing)
                    .accessibilityHint(String(localized: "Takes these hosts out of the program's scope", comment: "VoiceOver: what Remove on a scope line does"))
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }

    private func remove() async {
        state = .removing
        switch await model.write({ api throws(DaemonRequestError) in try await api.removeScopeHosts(program: scope.program, hosts: scope.hosts) }) {
        case .success(let done): state = .removed(any: !done.removed.isEmpty)
        case .failure(let box): state = .failed(failureWords(box.failure, macPlace: String(localized: "Terminal: dotx scope list", comment: "Where on the Mac: the scopes")))
        }
    }
}

/// The footer of a run's final answer (plan §24): copy, the reactions on it and the menu that adds one (docs/runs.md), and
/// the time the answer came. Quiet ink glyphs of one weight, close together; drawn under the final answer alone.
struct ReactionsBar: View {
    let at: Date
    let on: Set<String>
    let toggle: (ReactionKind) -> Void
    let copy: () -> Void

    var body: some View {
        HStack(spacing: Space.xs) {
            Button(action: copy) { glyph("square.on.square") }
                .buttonStyle(.plain)
                .accessibilityLabel(String(localized: "Copy the answer", comment: "VoiceOver: copies Dot's answer"))
            ForEach(ReactionKind.allCases.filter { on.contains($0.rawValue) }) { reaction in
                Button { toggle(reaction) } label: {
                    Text(reaction.emoji).font(.footnote).padding(.horizontal, Space.xs).frame(minHeight: Metric.toolRow)
                        .background(Tone.nested, in: Capsule())
                }
                .buttonStyle(.plain)
                .accessibilityLabel(String(localized: "Remove reaction: \(reaction.meaning)", comment: "VoiceOver: takes a reaction off; the argument is its meaning"))
            }
            Menu {
                ForEach(ReactionKind.allCases) { reaction in
                    Button { toggle(reaction) } label: { Text(verbatim: "\(reaction.emoji)  \(reaction.meaning)") }
                }
            } label: {
                glyph("face.smiling")
            }
            .accessibilityLabel(String(localized: "React", comment: "VoiceOver: the menu of reactions under an answer"))
            Text(at.formatted(date: .omitted, time: .shortened)).textRole(.label).foregroundStyle(Tone.tertiary).tabularNumbers()
            Spacer(minLength: 0)
        }
    }

    private func glyph(_ name: String) -> some View {
        Image(systemName: name)
            .font(.system(.footnote, weight: .regular))
            .symbolRenderingMode(.monochrome)
            .foregroundStyle(Tone.tertiary)
            .frame(width: 28, height: Metric.toolRow)
            .contentShape(Rectangle())
    }
}

/// The model's thinking of a step, a row of the stretch of work (items 1769 and 1880): one folded line in every state,
/// "Thinking" with its shimmer while it is written, its first sentence in the quiet ink once the step is stored; a tap
/// opens the whole of it in a box that scrolls in itself past 210 pt, the transcript staying where it is.
struct ThoughtRow: View {
    let text: String
    let live: Bool
    @State private var open: Bool = false
    @Environment(\.accessibilityReduceMotion) private var reduceMotion: Bool
    @Environment(\.disclosureToggled) private var disclosureToggled: @MainActor () -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            Button {
                disclosureToggled()
                open.toggle()
            } label: {
                HStack(spacing: Space.xs) {
                    Symbol(name: "brain", context: .tool).foregroundStyle(Tone.tertiary).frame(width: Metric.iconSlot)
                    if live {
                        Text(String(localized: "Thinking", comment: "Capsule: the run's model is thinking")).textRole(.footnote).modifier(Shimmer())
                    } else {
                        // Only the word once the step is stored (item 1904, the owner): the thinking is read opened.
                        Text(String(localized: "Thought", comment: "Work log: a step's thinking, folded")).textRole(.footnote).foregroundStyle(Tone.secondary)
                    }
                    Spacer(minLength: Space.xs)
                    Symbol(name: "chevron.down", context: .status).foregroundStyle(Tone.glyph).rotationEffect(.degrees(open ? 180 : 0))
                }
                .frame(minHeight: Metric.toolRow)
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .haptic(.selection, trigger: open)
            .accessibilityLabel(live ? String(localized: "Thinking", comment: "Capsule: the run's model is thinking") : String(localized: "Thought", comment: "Work log: a step's thinking, folded"))
            .accessibilityIdentifier("thought.row")
            .accessibilityValue(open ? String(localized: "Expanded", comment: "VoiceOver value of an open disclosure") : String(localized: "Collapsed", comment: "VoiceOver value of a closed disclosure"))
            .accessibilityHint(String(localized: "Shows the whole thinking", comment: "VoiceOver hint of a thinking row"))
            if open {
                OutputBox(text: text, role: .footnote, points: 0, ink: Tone.secondary, anchorsAtEnd: live)
                .padding(.leading, Metric.iconSlot + Space.xs)
                .padding(.bottom, Space.xs)
                .transition(.opacity)
            }
        }
        .animation(motionAnimation(.disclosure, reduceMotion: reduceMotion), value: open)
    }
}

/// Dot's mark on a row of its own tools (item 1769), as another coding agent marks its own calls with its name: Dot's face in the quiet
/// ink of the work log, the size of a tool's symbol, scaling with the text.
struct DotMark: View {
    @ScaledMetric(relativeTo: .footnote) private var size: CGFloat = 13

    var body: some View {
        ZStack {
            Circle().fill(Tone.tertiary)
            HStack(spacing: size * 0.15) {
                Capsule().fill(Tone.ground).frame(width: size * 0.12, height: size * 0.24)
                Capsule().fill(Tone.ground).frame(width: size * 0.12, height: size * 0.24)
            }
            .offset(y: -size * 0.02)
        }
        .frame(width: size, height: size)
        .accessibilityHidden(true)
    }
}

/// A helper of the stream's group and the row every helper list draws of it (`HelperRowView`).
struct HelperEntry: Equatable, Sendable {
    let helper: HelperView
    let line: HelperRowLine
}

/// How many helpers of a group stand in one state.
struct HelperTally: Equatable, Sendable {
    let state: HelperState
    let count: Int
}

/// The group's states in the order its line says them: what works first, then what waits on the owner, then what
/// ended (failed before stopped before done); a state no helper is in is left out. Pure.
func helperTallies(_ states: [HelperState]) -> [HelperTally] {
    let order: [HelperState] = [.working, .stopping, .waitingOnYou, .failed, .stopped, .done]
    return order.compactMap { state in
        let count: Int = states.filter { $0 == state }.count
        return count == 0 ? nil : HelperTally(state: state, count: count)
    }
}

/// One state's count in words ("2 working", "1 done"). Pure.
func helperTallyWords(_ tally: HelperTally) -> String {
    switch tally.state {
    case .working: String(localized: "\(tally.count) working", comment: "Helpers group: how many helpers work now")
    case .stopping: String(localized: "\(tally.count) stopping", comment: "Helpers group: how many helpers are being stopped")
    case .waitingOnYou: String(localized: "\(tally.count) waiting on you", comment: "Helpers group: how many helpers wait for the owner")
    case .failed: String(localized: "\(tally.count) failed", comment: "Helpers group: how many helpers failed")
    case .stopped: String(localized: "\(tally.count) stopped", comment: "Helpers group: how many helpers the owner stopped")
    case .done: String(localized: "\(tally.count) done", comment: "Helpers group: how many helpers finished")
    }
}

/// The ink of a helper's state in the group: blue while it works, amber while it waits on the owner, red once it
/// failed, grey once it ended (item 1957). Pure.
func helperInk(_ state: HelperState) -> Color {
    switch state {
    case .working, .stopping: Tone.live
    case .waitingOnYou: Tone.warn
    case .failed: Tone.failure
    case .done, .stopped: Tone.tertiary
    }
}

/// The group's time: from its first helper's start to its last one's end, or on while one still works. Pure.
func helperGroupSpan(_ helpers: [HelperView]) -> (start: Date, end: Date?) {
    let start: Double = helpers.map(\.startedAt).min() ?? 0
    let live: Bool = helpers.contains { helperState($0.status).isLive }
    let end: Double? = live ? nil : helpers.map { $0.finishedAt ?? $0.startedAt }.max()
    return (Date(timeIntervalSince1970: start), end.map { Date(timeIntervalSince1970: $0) })
}

/// The helpers a run started, as ONE row of the stream (item 1957, after the owner's reference of another coding
/// agent's subagents): their providers' marks overlapping, "2 helpers", under it what they do in their states' inks
/// ("1 working · 1 done"), the group's time and a chevron. A tap opens a card of one row per helper, each opening its
/// own chat.
struct HelperGroupRow: View {
    let lines: [HelperEntry]
    let open: (String) -> Void
    @State private var expanded: Bool = false
    @Environment(\.accessibilityReduceMotion) private var reduceMotion: Bool
    @Environment(\.dynamicTypeSize) private var dynamicTypeSize: DynamicTypeSize

    var body: some View {
        let large: Bool = dynamicTypeSize.isAccessibilitySize
        let states: [HelperState] = lines.map { helperState($0.helper.status) }
        let tallies: [HelperTally] = helperTallies(states)
        let span: (start: Date, end: Date?) = helperGroupSpan(lines.map(\.helper))
        let title: String = String(localized: "\(lines.count) helpers", comment: "Helpers group: how many helpers the run started")
        VStack(alignment: .leading, spacing: Space.xs) {
            Button {
                withAnimation(motionAnimation(.disclosure, reduceMotion: reduceMotion)) { expanded.toggle() }
            } label: {
                HStack(spacing: Space.s) {
                    ProviderMarks(providers: lines.map(\.helper.provider))
                    // At the accessibility sizes the words wrap whole and the clock stands under them: beside them it
                    // cut "2 helpers" to "2 hel…".
                    VStack(alignment: .leading, spacing: 1) {
                        Text(title).textRole(.footnote).foregroundStyle(Tone.text).lineLimit(large ? nil : 1)
                        Text(talliesText(tallies)).textRole(.label).lineLimit(large ? nil : 2)
                        if large { HelperClock(start: span.start, end: span.end) }
                    }
                    Spacer(minLength: Space.xs)
                    if !large { HelperClock(start: span.start, end: span.end) }
                    Symbol(name: expanded ? "chevron.up" : "chevron.down", context: .chevron).foregroundStyle(Tone.glyph)
                }
                .frame(minHeight: Metric.hit)
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .accessibilityElement(children: .ignore)
            .accessibilityLabel(([title] + tallies.map(helperTallyWords)).joined(separator: ", "))
            .accessibilityValue(
                expanded
                    ? String(localized: "Expanded", comment: "VoiceOver value of an open group")
                    : String(localized: "Collapsed", comment: "VoiceOver value of a closed group"))
            .accessibilityHint(
                expanded
                    ? String(localized: "Hides the helpers", comment: "VoiceOver hint of the open helpers group")
                    : String(localized: "Shows each helper", comment: "VoiceOver hint of the closed helpers group"))
            .accessibilityAddTraits(.isButton)
            .accessibilityIdentifier("helpers.group")
            if expanded {
                VStack(alignment: .leading, spacing: 0) {
                    ForEach(lines, id: \.helper.runId) { line in
                        HelperRowView(line: line.line, open: { open(line.helper.threadId) }, stop: nil)
                    }
                }
                .padding(.horizontal, Space.s)
                .padding(.vertical, Space.xxs)
                .background(Tone.card, in: RoundedRectangle(cornerRadius: Radius.inner, style: .continuous))
                .transition(.opacity)
            }
        }
    }

    /// "1 working · 1 done", each count in its state's ink, the dots between in grey.
    private func talliesText(_ tallies: [HelperTally]) -> AttributedString {
        var text: AttributedString = AttributedString()
        for (index, tally) in tallies.enumerated() {
            if index > 0 {
                var dot: AttributedString = AttributedString(" · ")
                dot.foregroundColor = Tone.tertiary
                text += dot
            }
            var words: AttributedString = AttributedString(helperTallyWords(tally))
            words.foregroundColor = helperInk(tally.state)
            text += words
        }
        return text
    }
}

/// The providers' marks of a group, overlapping, at most three (the owner's reference).
struct ProviderMarks: View {
    let providers: [String]
    @ScaledMetric(relativeTo: .footnote) private var size: CGFloat = 26

    var body: some View {
        HStack(spacing: -size * 0.35) {
            ForEach(Array(providers.prefix(3).enumerated()), id: \.offset) { _, provider in
                Image(providerMarkAsset(provider)).resizable().renderingMode(.template).scaledToFit()
                    .foregroundStyle(Tone.secondary)
                    .padding(size * 0.24)
                    .frame(width: size, height: size)
                    .background(Tone.nested, in: Circle())
                    // The ground around each disc keeps the overlap legible without a stroke (plan §3: no strokes).
                    .padding(1.5)
                    .background(Tone.ground, in: Circle())
            }
        }
        .accessibilityHidden(true)
    }
}

/// A clock of the helpers' time, ticking from their start while one works (`end` nil), fixed once they all ended.
struct HelperClock: View {
    let start: Date
    let end: Date?

    var body: some View {
        // Ticks counted from the start: a schedule from `.now` began again at every drawing.
        TimelineView(.periodic(from: start, by: 1)) { context in
            Text(elapsedWords(from: start, to: end ?? context.date)).textRole(.label).foregroundStyle(Tone.tertiary)
                .tabularNumbers().lineLimit(1).fixedSize()
        }
        .accessibilityHidden(true)
    }
}
