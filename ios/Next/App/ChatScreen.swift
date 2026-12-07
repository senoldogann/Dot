import DotEngine
import SwiftUI
import UIKit

/// The chat screen's drawings, counted by reference (writing it draws nothing again). Debug builds with
/// `-DotNextRenderMeter 1` show the count to the UI tests, which check that a scene settles (item 1932).
@MainActor
final class RenderMeter {
    private(set) var count: Int = 0

    func counted() -> Int {
        count += 1
        return count
    }

    static var shown: Bool {
        #if DEBUG
            UserDefaults.standard.bool(forKey: "DotNextRenderMeter")
        #else
            false
        #endif
    }
}

/// What the transcript's scroll says to the follow (item 2110): whether it is at its end, and where it stands, in whole points.
struct ScrollFacts: Equatable {
    let atEnd: Bool
    let offset: Int
    /// Where it stands as `ScrollPosition.scrollTo(y:)` counts it: from the content's top, under the top inset (the bars and
    /// the strip of helper chats), where `offset` counts the inset in (item 2639).
    let scrolledTo: Int
}

/// Where the transcript's messages stand, and the top of the scroll view, so leaving the chat can remember the message
/// at the top without drawing the screen on every scroll (item 2577). A class, so writing it draws nothing again.
final class ReadSample {
    var viewTop: Double = 0
    var rows: [String: (top: Double, bottom: Double)] = [:]
    /// Where the scroll stands as `ScrollPosition.scrollTo(y:)` counts it, in whole points, for the step into the kept
    /// message once it stands at the top.
    var contentY: Double = 0
}

/// What stands at a chat's end: its last row, and the line under it that says a run starts or works. The chat follows
/// a change of it, never a change of its height (item 1932).
struct ChatEnd: Equatable {
    let last: TranscriptItem?
    let starting: Bool
    let run: String?
}

/// Whether a chat has a stream to open: not while it is a new chat's outbox key the daemon has not named yet (item 2025),
/// which it would answer 404, and the chat would read as deleted. Pure.
func chatHasStream(_ thread: String, starting: [String: String]) -> Bool {
    starting[thread] == nil
}

/// One chat (wave N2, plan §4.1): the transcript with its work log, the ask dock in the composer's place, the
/// composer with Send / Queue / Stop, the queue with its edit, the header's quick panels and the run inspector.
struct ChatScreen: View {
    let thread: String
    /// A panel open at once (the debug fixtures); `nil` in the app.
    let initialPanel: ChatPanel?
    /// Begins the edit of the first queued message at once (the debug fixtures); `false` in the app.
    let editsFirstQueued: Bool
    /// The search's find of a message in this chat: the chat opens with Find in chat on its word, at that message.
    let find: ChatFind?
    @Environment(AppModel.self) private var model: AppModel
    @AppStorage("toolCallMode") private var toolModeRaw: String = DotEngine.ToolCallMode.hideAll.rawValue
    @AppStorage(PrefKey.showSteps) private var showStepsEverywhere: Bool = true
    @AppStorage("responseStreaming") private var streaming: Bool = true
    @AppStorage("followUp") private var followUpRaw: String = FollowUp.queue.rawValue
    @AppStorage(PrefKey.readingWidth) private var readingWidthRaw: String = ReadingWidth.standard.rawValue
    /// The composer's words and the queued message being edited (item 2633): read by the composer alone.
    @State private var composer: ComposerDraft = ComposerDraft()
    /// A message the owner quoted by a swipe or the menu (item 1972): its words ride on the next message as a "> quote".
    @State private var quoted: String?
    @State private var attachments: [ComposerAttachment] = []
    @State private var keepingMessage: Bool = false
    @State private var panel: ChatPanel?
    @State private var dockFolded: Bool = false
    @State private var shownAsks: [DockEntry] = []
    @State private var dismissedAsks: Set<String> = []
    @State private var position: ScrollPosition = ScrollPosition()
    /// The message this chat was left on, when it is still the one to open at (item 2577). Nil opens at the newest.
    @State private var keptPlace: ReadPlace? = nil
    /// The saved message was not in the chat, so the open falls back to the newest.
    @State private var gaveUp: Bool = false
    /// The open has decided where to stand, so later drawings do not keep measuring the plan.
    @State private var placeSettled: Bool = false
    /// The rows and the view's top, written as the chat scrolls.
    @State private var sample: ReadSample = ReadSample()
    /// The transcript follows new words (the owner is at its end, or went back to it).
    @State private var pinned: Bool = true
    /// The owner's finger moves the transcript, or it glides on after it.
    @State private var ownerScrolls: Bool = false
    @State private var showsJump: Bool = false
    /// Whether the transcript is at its end now, as the scroll last said.
    @State private var atEnd: Bool = true
    /// Reading the page of runs before those the chat holds ("Load earlier activity").
    @State private var earlierLoad: EarlierLoad = .idle
    /// The blocks the transcript draws (item 2633): the newest, until the owner scrolls up past them.
    @State private var window: TranscriptWindow = .newest
    /// How many times the screen was drawn, for the debug render meter (item 1932).
    @State private var renders: RenderMeter = RenderMeter()
    @State private var toast: ToastMessage?
    @State private var stopping: Bool = false
    /// The steps shown for this chat from the live line (item 1769), over a tool mode that hides them; never with "Show
    /// steps" off, which shows no step (item 2128).
    @State private var stepsShown: Bool = false
    /// The helper whose chat a row of the stream opened (item 1909).
    @State private var openedHelper: HelperChatRef?
    /// The task the tasks sheet or a toast opened (item 2013).
    @State private var openedTask: String?
    /// Where the owner's last message went, when it went to another task than this screen's (item 2013).
    @State private var routeToast: RoutedSend?
    /// The routed message whose "Move to" picker is open.
    @State private var moving: RoutedSend?
    /// The chat whose screen pushed this one, for "Back to the chat".
    @Environment(\.pushedFrom) private var pushedFrom: String?
    @Environment(\.dismiss) private var dismiss: DismissAction
    /// The answer of a side question (`/btw`), shown in an alert.
    @State private var aside: SideAnswer?
    /// This chat's changed files, for the `#` picker.
    @State private var changedFiles: RunChanges?
    /// "Plan first" for the next message, set in the chat's settings (PLAN §24); spent by that message.
    @State private var planFirst: Bool = false
    /// A choice for the next message alone armed in the chat's settings (`ultrathink`, `ultracode`, item 251), `nil` for none.
    @State private var once: String?
    @Environment(\.horizontalSizeClass) private var sizeClass: UserInterfaceSizeClass?
    @Environment(\.scenePhase) private var scenePhase: ScenePhase
    @Environment(\.dynamicTypeSize) private var dynamicTypeSize: DynamicTypeSize
    @Environment(\.locale) private var locale: Locale
    /// The bot this chat belongs to (PLAN §27): its header and "Ask <name>"; `nil` for a plain chat.
    @Environment(\.botChat) private var botChat: BotChat?
    @Environment(\.chatSwitch) private var chatSwitch: ChatSwitch?
    /// Find in chat (the bot menu's): the words looked for and which find is shown; `nil` while the bar is closed.
    @State private var finding: String?
    @State private var findIndex: Int = 0
    /// The snippet of the search's find this chat opened at, until its message is scrolled to.
    @State private var findSnippet: String?
    /// How far a drag to the left slides the rows to show when each message was written (item 2450).
    @State private var timeReveal: TimeReveal = TimeReveal()

    init(thread: String, initialPanel: ChatPanel?, editsFirstQueued: Bool, find: ChatFind?) {
        self.thread = thread
        self.initialPanel = initialPanel
        self.editsFirstQueued = editsFirstQueued
        self.find = find
        // A chat left on a message opens with that message already at the top of the first frame (item 2577). A find of
        // the search still opens on its find. The place is read before the view exists, so nothing paints at the end
        // and then jumps.
        let place: ReadPlace? = find == nil ? ReadPlaceStore.read(thread, .standard) : nil
        _keptPlace = State(initialValue: place)
        if let place {
            _position = State(initialValue: ScrollPosition(id: place.messageId, anchor: .top))
            _pinned = State(initialValue: false)
            _atEnd = State(initialValue: false)
        } else {
            _position = State(initialValue: ScrollPosition())
            _pinned = State(initialValue: true)
            _atEnd = State(initialValue: true)
        }
    }

    private var chat: ChatProjection? { model.chat(thread) }
    private var view: ThreadView? { chat?.view }
    /// The chat's own runs (`ownRuns`): a helper's own chat shows the run that is its work.
    private var ownRuns: [RunRecord] { view.map(DotEngine.ownRuns(of:)) ?? [] }
    private var activeRun: RunRecord? { ownRuns.last { $0.isActive } }
    private var helpers: [HelperView] { view?.helpers ?? [] }
    /// The helpers the chat's newest run started (item 1880): the pill counts these, never an older run's.
    private var newestRunHelpers: [HelperView] {
        guard let run = ownRuns.last else { return [] }
        return helpers.filter { $0.parentRunId == run.id }
    }
    /// The tool mode the owner chose (Settings › Appearance); Hide all, the web's "What it is doing", until they choose.
    private var chosenMode: DotEngine.ToolCallMode { DotEngine.ToolCallMode(rawValue: toolModeRaw) ?? .hideAll }
    /// "Show steps" for this chat: its own where its This chat sheet set it, else the chat that started it (a helper's),
    /// else Settings › Chat's (item 1915).
    private var showsSteps: Bool { model.showsSteps(of: thread, everywhere: showStepsEverywhere) }
    /// Whether the steps are hidden, so that the live line says the work (items 1769 and 1915).
    private var linesTheWork: Bool { !showsSteps || chosenMode == .hideAll || chosenMode == .zen }
    private var mode: DotEngine.ToolCallMode { stepsShown && showsSteps && linesTheWork ? .showAll : chosenMode }

    /// What the live line says the run does now. Every mode but Zen draws what the run says on the way to its calls as
    /// its message, right above the line, which then says the call at hand rather than those words again (item 2472);
    /// Zen folds those words away, and the line says them (item 1131).
    private func lineNow(of chat: ChatProjection, run: String) -> WorkNow? {
        showsSteps && mode == .zen
            ? workNow(of: chat, run: run, stopping: stopping)
            : workNowBesideMessages(of: chat, run: run, stopping: stopping)
    }
    private var followUp: FollowUp { FollowUp(rawValue: followUpRaw) ?? .queue }
    private var phase: ChatPhase { chatPhase(of: view) }

    /// The transcript and its blocks, built once per change of what they are made of (item 2633: `ChatShown`); `body`
    /// reads it once and hands it on.
    private var built: ChatDrawn {
        // Before the chat's picture is opened (a new chat the daemon just named, item 1849) its own messages still show.
        model.shown(thread).drawn(of: chat ?? ChatProjection(threadId: thread), key: shownKey(showsSteps ? .steps(mode) : .conversation))
    }

    /// Show steps off (items 1915, 1976 and 2128): the chat told as a conversation, with no step of any kind, while a run
    /// works or once it ended; the live line's tap opens This chat, whose switch shows them.
    private func shownKey(_ telling: Telling) -> ShownKey {
        ShownKey(
            version: model.chatVersion(thread), pending: model.pending(in: thread), telling: telling, streaming: streaming,
            context: TranscriptContext(answeredHere: model.answeredHere))
    }

    private func transcript(in mode: DotEngine.ToolCallMode) -> [TranscriptItem] {
        model.shown(thread).transcript(of: chat ?? ChatProjection(threadId: thread), key: shownKey(.steps(mode)))
    }

    /// The asks waiting, the choice cards among them (item 2457), which the transcript draws where they were asked.
    private var dockWithChoices: [DockEntry] {
        let ownRunIds: Set<String> = Set(ownRuns.map(\.id))
        return dockEntries(
            asks: view?.asks ?? [], chatRuns: ownRunIds, outbox: model.outbox, online: model.online, local: model.askPhases,
            shown: shownAsks, decided: decidedAsks, answeredHere: model.answeredHere
        ).filter { !dismissedAsks.contains($0.id) }
    }

    private var dock: [DockEntry] { dockedEntries(dockWithChoices) }

    /// How each ask of the transcript ended, by approval id, read once per picture (`ChatShown`).
    private var decidedAsks: [String: String] { model.shown(thread).decidedAsks(of: chat, version: model.chatVersion(thread)) }

    var body: some View {
        let drawings: Int = renders.counted()
        let drawn: ChatDrawn = built
        let items: [TranscriptItem] = drawn.items
        if OpenMeter.shared.measuring { OpenMeter.shared.rendered(rows: (finding == nil ? window : .all).drawn(drawn.blocks).count) }
        return content(drawn)
            .background(Tone.ground)
            .navigationTitle(view?.thread.title ?? model.list.rows.first { $0.summary.id == thread }?.summary.title ?? model.firstWords(of: thread) ?? model.startingChats[thread] ?? "")
            .navigationSubtitle(botChat == nil ? subtitle : "")
            .navigationBarTitleDisplayMode(.inline)
            .modifier(HelperChats(thread: thread, helpers: helpers.map(\.threadId), opened: $openedHelper))
            .navigationDestination(item: $openedTask) { taskThread in
                ChatScreen(thread: taskThread, initialPanel: nil, editsFirstQueued: false, find: nil).environment(\.pushedFrom, thread)
            }
            .overlay(alignment: .topLeading) {
                if RenderMeter.shown {
                    Text(verbatim: "\(drawings)").font(.system(size: 1)).opacity(0.01).accessibilityIdentifier("debug.renders")
                }
            }
            .toolbar(sizeClass == .regular ? .automatic : .hidden, for: .tabBar)
            .toolbar { chrome }
            .liveFollow(thread: thread)
            .sheet(item: $panel) { panel in sheet(panel) }
            .toastHost($toast, seconds: 4) { _ in }
            .modifier(RouteToastHost(thread: thread, routeToast: $routeToast, moving: $moving, open: { openTask($0) }, tell: { toast = $0 }))
            .onAppear {
                PhaseMeter.enter("chat")
                #if DEBUG
                    AutoScroller.start()
                #endif
                // A chat the daemon has not named yet has no stream (item 2025): its outbox key is not opened, which the
                // daemon would answer 404 and the chat would read as deleted; the named thread opens at the swap below.
                if chatHasStream(thread, starting: model.startingChats) { model.open(thread) }
                composer.text = model.draft(of: thread)
                if let initialPanel { panel = initialPanel }
                if editsFirstQueued, let first = view?.queue.messages.first {
                    composer.text = String(localized: "And book the car service too", comment: "Debug fixture: a half-written draft kept while a queued message is edited")
                    beginEdit(first)
                }
            }
            .onDisappear {
                PhaseMeter.enter("list")
                rememberReading()
                if chatHasStream(thread, starting: model.startingChats) { model.close(thread) }
                if composer.edit == nil { model.keep(draft: composer.text, of: thread) }
            }
            .onChange(of: scenePhase) { _, phase in
                if phase != .active { rememberReading() }
            }
            // A new chat keeps this screen when the daemon names it (item 2025): the outbox key's opening is closed and the
            // named thread opened, so its stream and its answer reach the screen; the words typed meanwhile go with it.
            .onChange(of: thread) { old, new in
                window = .newest
                if chatHasStream(old, starting: model.startingChats) { model.close(old) }
                model.open(new)
                if composer.edit == nil { model.keep(draft: composer.text, of: new) }
            }
            .onChange(of: dock) { _, entries in shownAsks = entries }
            .onChange(of: activeRun?.id) { _, run in if run == nil { stopping = false } }
            .onChange(of: items.count) { _, _ in LatencyProbe.saw(items: items, model: model) }
            .task { await model.loadModels() }
            .task { OutputBox.warmUp() }
            .modifier(ComposerLists(thread: thread, lastRun: ownRuns.last?.id, changedFiles: $changedFiles, aside: $aside))
            .task { await LatencyProbe.run(thread: thread, model: model) }
            .modifier(FrameMeterHook(running: activeRun != nil))
            .onKeyPress(.escape) {
                if panel != nil {
                    panel = nil
                    return .handled
                }
                return .ignored
            }
    }

    // MARK: The transcript

    /// Shows the chat's end while the owner is there: a few scrolls over half a second, then none. The lazy stack learns
    /// the true heights of the rows a scroll brings into sight, so one scroll lands short of the end; the later passes
    /// reach it, and the follow ends there instead of chasing every height change (item 1932). The first pass waits for
    /// the next turn of the main actor, after the new words are laid out, so they never stand under the composer.
    private func showEnd() async {
        for pause in [0, 60, 150, 300] {
            do { try await Task.sleep(for: .milliseconds(pause)) } catch { return }
            guard pinned, !ownerScrolls else { return }
            position.scrollTo(edge: .bottom)
        }
    }

    @ViewBuilder private func content(_ drawn: ChatDrawn) -> some View {
        let items: [TranscriptItem] = drawn.items
        if chat?.freshness == .deleted, items.isEmpty {
            EmptyState(
                title: String(localized: "This chat was deleted", comment: "Chat subtitle: the chat was deleted on the Mac or the web"), systemImage: "trash",
                detail: String(localized: "It was deleted on your Mac or another device.", comment: "Empty state of a deleted chat"), actionTitle: nil, action: {})
        } else if items.isEmpty, model.transport == .offline || model.transport == .keyRefused {
            EmptyState(
                title: model.transport == .keyRefused
                    ? String(localized: "This phone's key was refused", comment: "Chat subtitle: the Mac no longer takes this phone's key")
                    : String(localized: "Can't reach your Mac", comment: "Empty chat when offline with nothing saved"),
                systemImage: "wifi.slash",
                detail: model.transport == .keyRefused
                    ? String(localized: "Pair this phone again in Settings.", comment: "Empty chat when the key was refused")
                    : String(localized: "Nothing of this chat is saved on this phone yet. It loads once the phone reaches your Mac.", comment: "Empty chat when offline with nothing saved"),
                actionTitle: nil, action: {})
        } else {
            transcriptView(drawn)
        }
    }

    private func transcriptView(_ drawn: ChatDrawn) -> some View {
        let items: [TranscriptItem] = drawn.items
        return ScrollView {
            LazyVStack(alignment: .leading, spacing: Space.m) {
                if chat?.freshness == .deleted {
                    Notice(tone: .info, message: String(localized: "This chat was deleted", comment: "Chat subtitle: the chat was deleted on the Mac or the web"), dismiss: nil)
                }
                if let unreadable = chat?.unreadable, unreadable > 0 {
                    Notice(tone: .info, message: String(localized: "\(unreadable) steps could not be shown", comment: "Notice in a chat: frames the app could not read; the argument is how many"), dismiss: nil)
                }
                // A long chat draws its newest blocks (item 2633); Find in chat looks through every one.
                let blocks: [TranscriptBlock] = Array((finding == nil ? window : .all).drawn(drawn.blocks))
                let hidden: Bool = blocks.count < drawn.blocks.count
                if hidden || chat?.hasEarlier == true, let first = blocks.first?.id {
                    // A long chat opens with its newest blocks and its newest page of runs; the pill draws the blocks
                    // before, then reads the page before, on a tap or as the owner's own scroll reaches it, and the row
                    // that was first stays where it stood.
                    LoadEarlierPill(state: hidden ? .idle : earlierLoad) { showEarlier(keeping: first) }
                        .onAppear { if ownerScrolls, hidden || earlierLoad == .idle { showEarlier(keeping: first) } }
                }
                ForEach(blocks) { block in
                    // The open check counts the row views a lazy stack makes (debug builds, item 2633).
                    let _ = OpenMeter.shared.rowMade()
                    Group {
                        switch block {
                        case .item(let item): row(item)
                        case .steps(let rows): StepRun(rows: rows)
                        }
                    }
                    // A drag of the chat to the left shows when each message was written (item 2450).
                    .modifier(TimeColumn(id: block.id, thread: thread, reveal: timeReveal))
                    .onGeometryChange(for: CGRect?.self) { proxy in
                        isReadAnchor(block.id) ? proxy.frame(in: .global) : nil
                    } action: { rect in
                        guard let rect else { return }
                        sample.rows[block.id] = (Double(rect.minY), Double(rect.maxY))
                    }
                    .id(block.id)
                }
                if startingSince != nil {
                    // The message went out and no run has started yet: motion at once, replaced in place by the run's
                    // own line (item 1919). Nothing more is claimed than that it starts.
                    StartingLine()
                }
                if let run = activeRun, let chat, let now = lineNow(of: chat, run: run.id) {
                    // An ask that waits on the owner is the dock's, never this line's.
                    if !stopping, now != .waitingForYou, case .tool(let step)? = activity(of: chat, run: run.id), let waiting = waitingWords(step) {
                        // While the run waits on something, one quiet line says on what in every mode (item 1909); Stop
                        // is the composer's (item 2105), so the line offers only Details. An ask of the owner's comes first: the run
                        // waits on them, not on its command, and the line says so (item 1932).
                        WaitingLine(words: waiting, details: { panel = .inspector })
                    } else if stepsShown, showsSteps, linesTheWork, streamDrawsTheWork(now) {
                        // The steps opened from the line draw the work themselves: the line only folds them back (item 2240).
                        HideStepsLine { stepsShown = false }
                    } else if linesTheWork || now == .queued || now == .typing {
                        // With the steps shown too, while the run has no row to show yet (it waits to start, or its model
                        // has not answered), the line moves so the chat never stands still (item 1919).
                        WorkLineView(
                            now: now, summary: workSummary(of: chat, run: run.id), stepsShown: stepsShown && showsSteps,
                            face: WorkLineFace(id: botChat?.record.id ?? dotAgentId, look: botChat?.record.look),
                            speaker: showsSteps ? nil : WorkLineSpeaker(since: Date(timeIntervalSince1970: run.createdAt))
                        ) {
                            if showsSteps { stepsShown.toggle() } else { panel = .inspector }
                        }
                    }
                }
                ChatDrafts(thread: thread)
            }
            .frame(maxWidth: proseWidth)
            .frame(maxWidth: .infinity)
            .padding(.horizontal, Space.gutter)
            .padding(.vertical, Space.m)
            .modifier(TimeShift(reveal: timeReveal))
            // Hidden until a saved place has been applied, so the first thing drawn is that message, not the top.
            .opacity(holdingThePlace ? 0 : 1)
        }
        // The window's first block stays where it is once the chat's view is in (item 2633): a block that streams in at the
        // end adds to the window and never pushes one out of its top, which would move the rows under the owner's eyes.
        .onChange(of: chat?.view != nil && !items.isEmpty, initial: true) { _, ready in
            guard ready, window == .newest, let first = TranscriptWindow.newest.drawn(built.blocks).first?.id else { return }
            window = .from(first)
        }
        // The scroll view is made again when the chat's first rows arrive (item 2618), so that the opening at the end
        // below is that of a scroll view with rows. The opening anchor applies once, to the first layout: a chat whose
        // rows came after it (a chat not yet on the phone, a slow phone, the fixtures every time) opened at its top, and
        // the follow's passes then scrolled to an end the lazy stack had only estimated, past every row at large text:
        // an empty screen until the owner scrolled (ios.yml run 47338524782). Made with its rows, it opens at the end it
        // measured.
        .id(items.isEmpty)
        // The transcript by its own name: the strip of a chat's helpers under the header is a scroll view too, and the first
        // one on iOS 27, so a test's swipe on "the first scroll view" moved the strip, not the chat.
        .accessibilityElement(children: .contain)
        .accessibilityIdentifier("chat.transcript")
        .overlay {
            if items.isEmpty, chat?.freshness != .deleted {
                LoadingState(message: String(localized: "Syncing…", comment: "Chat subtitle: the chat is being brought up to date"))
            }
        }
        // A short chat stands at the top under the header; a long one with nothing saved opens at its end, its first
        // frame drawn there (item 2132). A chat left on a message opens with that message at the top of the first frame
        // (item 2577). A saved message that is gone still opens at the end.
        .defaultScrollAnchor(.top, for: .alignment)
        .modifier(EndOpening(atEnd: keptPlace == nil))
        .scrollPosition($position)
        .onGeometryChange(for: CGFloat.self) { $0.frame(in: .global).minY } action: { sample.viewTop = Double($0) }
        .task(id: thread) { await settleReading() }
        // A row opened or closed by the owner stays where it is: the follow stops (see `disclosureToggled`).
        .environment(\.disclosureToggled, { pinned = false })
        .scrollDismissesKeyboard(.interactively)
        .onScrollPhaseChange { _, now, context in
            if FrameMeter.measuresScrolls { FrameMeter.scrolls.scrollPhase(now) }
            // A finger that touches the transcript is the owner's before it moves it (`tracking`, item 2110): a follow pass
            // then would pull the page from under it.
            ownerScrolls = now == .tracking || now == .interacting || now == .decelerating
            // Whether the end is away is read from the geometry as the scroll begins (item 1991): the value kept from the
            // last change may be older than the chat (one opened at a remembered place never changed it), and a stale "at the
            // end" would make the owner's first scroll start the follow.
            let geometry: ScrollGeometry = context.geometry
            atEnd = isAtEnd(distanceFromEnd: Double(geometry.contentSize.height + geometry.contentInsets.bottom - geometry.contentOffset.y - geometry.containerSize.height))
            pinned = followsAfterScroll(following: pinned, atEnd: atEnd, ownerScrolls: ownerScrolls, ownerMovedUp: false)
        }
        // Follow new words only while the owner is at the end (plan §13 S5, item 1848): their own move up stops it at once,
        // their scroll back to the end starts it again; words that grow the transcript never stop it (item 2110). The
        // offset is read in whole points, so words that only grow the content call nothing here.
        .onScrollGeometryChange(for: ScrollFacts.self) { geometry in
            ScrollFacts(
                atEnd: isAtEnd(distanceFromEnd: Double(geometry.contentSize.height + geometry.contentInsets.bottom - geometry.contentOffset.y - geometry.containerSize.height)),
                offset: Int(geometry.contentOffset.y.rounded()),
                scrolledTo: Int((geometry.contentOffset.y + geometry.contentInsets.top).rounded()))
        } action: { before, now in
            sample.contentY = Double(now.scrolledTo)
            atEnd = now.atEnd
            pinned = followsAfterScroll(following: pinned, atEnd: now.atEnd, ownerScrolls: ownerScrolls, ownerMovedUp: now.offset < before.offset)
        }
        // New words are followed when the transcript's end changes, never when its height does (item 1932): a lazy
        // stack estimates the rows out of sight, so its height moves as rows come into sight, and following each move
        // scrolled, which brought other rows into sight, which moved the height again, without end (the asks scene
        // held the phone at 100 % CPU). A newer end cancels the older one's passes.
        .task(id: ChatEnd(last: items.last, starting: startingSince != nil, run: activeRun?.id)) {
            await showEnd()
        }
        .task(id: pinned) {
            // The jump button comes after a short pause, so it does not flicker while words stream (debounced).
            if pinned {
                showsJump = false
                return
            }
            do { try await Task.sleep(for: .milliseconds(350)) } catch { return }
            showsJump = !pinned
        }
        .task(id: thread) {
            try? await Task.sleep(for: .milliseconds(80))
            await showEnd()
        }
        .safeAreaInset(edge: .bottom) { bottom(items) }
        .safeAreaInset(edge: .top) {
            VStack(spacing: 0) {
                // Its own view (item 2241): only the strip reads the main chat of a helper's sheet, never this screen.
                ChatSwitcherBar(thread: thread, helpers: helpers, run: ownRuns.last?.id, openHelper: { openedHelper = HelperChatRef(thread: $0) })
                // A task's own screen says whose task it is, and goes back to its chat (item 2013).
                if view?.thread.laneOf != nil, let tasks = view?.tasks {
                    LaneLine(chatTitle: tasks.chatTitle, back: { openTask(tasks.chatId) })
                }
                if let finding {
                    let found: [String] = findMatches(items, words: finding)
                    FindBar(
                        words: Binding(get: { self.finding ?? "" }, set: { self.finding = $0; findIndex = 0 }), index: findIndex, count: found.count,
                        step: { delta in
                            guard !found.isEmpty else { return }
                            findIndex = (findIndex + delta + found.count) % found.count
                            pinned = false
                            position.scrollTo(id: found[findIndex], anchor: .center)
                        },
                        close: { self.finding = nil }
                    )
                    // `initial`: a chat the search opened may hold its finds already when the bar appears.
                    .onChange(of: found.first, initial: true) { _, first in
                        guard let first else { return }
                        pinned = false
                        if let snippet = findSnippet {
                            // The search's message, once: later finds of the words go as Find in chat's own.
                            findSnippet = nil
                            findIndex = findStart(items, found: found, snippet: snippet)
                            position.scrollTo(id: found[findIndex], anchor: .center)
                        } else {
                            position.scrollTo(id: first, anchor: .center)
                        }
                    }
                }
            }
        }
        .task(id: thread) {
            // Opened from a find of the search: Find in chat on its word, at its message (once the chat has drawn).
            guard let find else { return }
            do { try await Task.sleep(for: .milliseconds(120)) } catch { return }
            findSnippet = find.snippet
            findIndex = 0
            finding = find.word
        }
    }

    /// Whether the transcript stays unseen until the saved message is in it, or it is known to be gone.
    /// The rows stay unseen until the saved place has been applied, so nothing paints at the top and then jumps.
    private var holdingThePlace: Bool { keptPlace != nil && !placeSettled }

    /// The ids of the messages the transcript draws now that a reading place can name.
    private func drawnAnchors() -> [String] {
        (finding == nil ? window : .all).drawn(built.blocks).map(\.id).filter(isReadAnchor)
    }

    /// What this open does with the saved place, from the messages drawn now. Only a drawn message is restored.
    private func readingPlan() -> Opening {
        guard let place = keptPlace else { return .newest }
        let anchors = drawnAnchors()
        if chat?.view == nil, anchors.isEmpty { return .load(place) }
        return openingPlace(place, loadedRuns: anchors.compactMap(runOfMessage), loadedMessages: anchors, more: (chat?.hasEarlier == true) && !gaveUp)
    }

    /// Puts the saved message at the top, or loads the page that holds it, or opens at the newest when it is gone.
    /// Nothing animates: a restore is the first frame, and a fallback does not slide.
    private func settleReading() async {
        guard keptPlace != nil else { return }
        for _ in 0..<40 {
            if Task.isCancelled { return }
            // The saved message among the blocks the window leaves out is drawn first (item 2633).
            if let place = keptPlace, chat?.view != nil {
                let reaching: TranscriptWindow = window.reaching(place.messageId, in: built.blocks)
                if reaching != window {
                    window = reaching
                    try? await Task.sleep(for: .milliseconds(50))
                    continue
                }
            }
            switch readingPlan() {
            case .restore(let place):
                pinned = false
                scrollWithoutMotion { position.scrollTo(id: place.messageId, anchor: .top) }
                await step(into: place)
                scrollWithoutMotion { placeSettled = true }
                return
            case .load:
                if chat?.view == nil {
                    try? await Task.sleep(for: .milliseconds(50))
                    continue
                }
                let loaded = await model.loadEarlier(thread)
                if !loaded {
                    fallBackToNewest()
                    return
                }
            case .newest:
                // Before the chat's view arrives, rows drawn from the phone's kept copy cannot say whether older runs
                // remain (`hasEarlier` reads the view), so the place is kept until the view can.
                if chat?.view == nil {
                    try? await Task.sleep(for: .milliseconds(50))
                    continue
                }
                fallBackToNewest()
                return
            }
        }
        fallBackToNewest()
    }

    /// Once the kept message stands at the top, scrolls the view the kept offset into it, held inside the message as it is
    /// drawn now (`stepInto`). One scroll by points, while the transcript is still unseen: the first frame scrolls to the
    /// message's own id, never to a mark nested in its row, which opened the chat at its message's top or at the chat's own
    /// top on iOS 27.2 (item 2639). The message is where the scroll put it once two frames in a row measure it at the same
    /// place, which iOS 26.5 makes the top of the screen under the bars and iOS 27.2 the scroll view's top below them: the
    /// step is measured from there, so it puts the message's top `offset` points above the scroll view's top, the edge
    /// `rememberReading` measured it from, on both, an offset of 0 too. One not measured within half a second stays where
    /// the scroll put it.
    private func step(into place: ReadPlace) async {
        var last: Double? = nil
        for _ in 0..<30 {
            if Task.isCancelled { return }
            try? await Task.sleep(for: .milliseconds(16))
            guard let row = sample.rows[place.messageId] else { continue }
            if row.top == last {
                let into: Double = stepInto(place, height: row.bottom - row.top)
                scrollWithoutMotion { position.scrollTo(y: CGFloat(sample.contentY + row.top - sample.viewTop + into)) }
                return
            }
            last = row.top
        }
        model.logger.warning(
            "read place step skipped: the message was not measured still thread=\(thread, privacy: .public) message=\(place.messageId, privacy: .public) offset=\(place.offset, privacy: .public) measured=\(last != nil, privacy: .public)")
    }

    private func fallBackToNewest() {
        ReadPlaceStore.forget(thread, .standard)
        gaveUp = true
        pinned = true
        scrollWithoutMotion {
            position.scrollTo(edge: .bottom)
            keptPlace = nil
            placeSettled = true
        }
    }

    /// Scrolls without animation, reduced motion included: the restore never slides into place.
    private func scrollWithoutMotion(_ change: () -> Void) {
        withTransaction(Transaction(animation: nil).disablingAnimations(), change)
    }

    /// The message at the top of the view, kept for the next open. At the newest message the place is forgotten, so the
    /// next open starts there as before.
    private func rememberReading() {
        // A message that left the transcript keeps its last frame in the sample; it must not be taken for the top.
        let drawn: Set<String> = Set(drawnAnchors())
        sample.rows = sample.rows.filter { drawn.contains($0.key) }
        guard !sample.rows.isEmpty else { return }
        if atEnd {
            ReadPlaceStore.forget(thread, .standard)
            return
        }
        let messages = sample.rows
            .map { PlacedMessage(id: $0.key, top: $0.value.top, bottom: $0.value.bottom) }
            .sorted { $0.top < $1.top }
        if let place = placeAtTop(messages, viewTop: sample.viewTop) {
            ReadPlaceStore.write(place, thread, .standard)
        }
    }

    /// Draws the blocks before the window, or once every block the phone holds is drawn reads the page of runs before
    /// them, keeping the row `anchor` (the first shown before) where it stood.
    private func showEarlier(keeping anchor: String) {
        let blocks: [TranscriptBlock] = built.blocks
        guard window.drawn(blocks).count < blocks.count else { return loadEarlier(keeping: anchor) }
        window = window.earlier(blocks)
        pinned = false
        Task {
            // Once the older rows are in the stack.
            try? await Task.sleep(for: .milliseconds(16))
            position.scrollTo(id: anchor, anchor: .top)
        }
    }

    /// Reads the page of runs before those held and keeps the row `anchor` (the first shown before it) at the top, so what
    /// the owner reads does not move; a failure stays on the pill, whose tap tries again. Every block is drawn from then
    /// on: the owner went back past the newest ones.
    private func loadEarlier(keeping anchor: String) {
        guard earlierLoad != .loading else { return }
        earlierLoad = .loading
        Task {
            let loaded: Bool = await model.loadEarlier(thread)
            earlierLoad = loaded ? .idle : .failed
            guard loaded else { return }
            window = .all
            pinned = false
            position.scrollTo(id: anchor, anchor: .top)
        }
    }

    @ViewBuilder private func row(_ item: TranscriptItem) -> some View {
        switch item {
        case .owner(let id, let text, let delivery, let files):
            VStack(alignment: .trailing, spacing: Space.xxs) {
                if !files.isEmpty {
                    OwnerFilesView(files: files)
                } else if id.hasPrefix("p:"), let sent = model.sentFiles[String(id.dropFirst(2))] {
                    // This phone's own message, before the Mac has its files: their previews at once (item 2109).
                    let key: String = String(id.dropFirst(2))
                    SentFilesView(files: sent.files, shares: uploadShares(of: model.outbox.first { $0.id == key }, count: sent.files.count, online: model.online))
                }
                OwnerMessage(text: text).modifier(OwnerMessageActions(item: id, text: text, thread: thread, toComposer: toComposer, quote: quoteMessage, tell: { toast = $0 }))
                // "Pending" (or why it was refused) until the Mac took the message; nothing once it did (item 1927).
                if let delivery, delivery != .delivered { deliveryLine(id: id, delivery: delivery) }
            }
            .frame(maxWidth: .infinity, alignment: .trailing)
            .swipeToQuote(text, quote: quoteMessage)
        case .note(_, let text):
            DotNoteRow(text: text)
        case .helperReport(_, let text):
            HelperReportRow(text: text)
        case .workReport(_, let report):
            WorkReportRow(report: report)
        case .modelSwitched(_, let from, let to, let reason):
            DotNoteRow(text: modelSwitchWords(from: from, to: to, reason: reason))
        case .agentEnded(_, let name, let status):
            DotNoteRow(text: agentEndedWords(name: name, status: status))
        case .sessionRenewed(_, let step):
            DotNoteRow(text: sessionRenewedWords(step: step))
        case .jobReplay(_, let steps, let seconds, let stoppedAt, let reason):
            DotNoteRow(text: jobReplayWords(steps: steps, seconds: seconds, stoppedAt: stoppedAt, reason: reason))
        case .automation(_, let title, let prompt):
            RoutineRow(title: title, prompt: prompt)
        case .answer(let id, let text, let writing, let endedAt):
            VStack(alignment: .leading, spacing: Space.xxs) {
                DotBubble(blank: text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty) {
                    AnswerBody(markdown: text, writing: writing)
                }
                .modifier(AnswerMessageActions(item: id, text: text, reactions: writing ? nil : focusReactions(of: id), quote: quoteMessage, tell: { toast = $0 }))
                // The reactions that stand on the final answer, once the run ended (plan §24, item 2571): its copy,
                // its reactions and its time are a long press and a drag away, not a row under it.
                if endedAt != nil, let target = chat.flatMap({ reactionTarget(of: id, in: $0) }) {
                    StandingReactions(
                        on: Set((view?.reactions ?? []).filter { $0.runId == target.run && $0.message == target.message }.map(\.reaction)),
                        toggle: { reaction in react(reaction, target: target) })
                }
            }
            .swipeToQuote(text, quote: quoteMessage)
        case .page(_, let page):
            ShownPageCard(page: page)
        case .chart(_, let chart):
            ShownChartCard(chart: chart)
        case .scopeAdded(_, let scope):
            ScopeAddedRow(scope: scope)
        case .images(_, let names):
            MadeImagesStrip(names: names)
        case .products(_, let products):
            VStack(alignment: .leading, spacing: Space.xs) {
                ExperimentalBadge()
                ShownProductsCard(products: products, ask: { text in
                    await model.send(text, thread: thread, steerInto: nil, files: [], picks: .none) != nil
                })
            }
        case .posts(_, let posts):
            ShownPostsCard(
                posts: posts, use: toComposer,
                copied: {
                    toast = ToastMessage(id: UUID(), text: String(localized: "Copied", comment: "Code block header after a copy"), systemImage: "checkmark", actionTitle: nil)
                })
        case .thought(_, let text, let live):
            ThoughtRow(text: text, live: live)
        case .tool(let entry):
            WorkToolRow(entry: entry)
        case .firstWords(_, let text):
            // Dot's first words as the run begins (item 2018), drawn as its short messages are.
            DotBubble(blank: firstWordsText(text).isEmpty) {
                AnswerBody(markdown: firstWordsText(text), writing: false)
            }
        case .plan:
            // The plan is the chip beside the capsule (item 1880), never a card in the stream.
            EmptyView()
        case .decision(let anchor):
            if anchor.choices.isEmpty {
                AskAnchorRow(anchor: anchor)
            } else {
                // A question asked while the run works (item 2457): its choice card, answered where it was asked.
                ChoiceCard(anchor: anchor, entry: choiceEntries(dockWithChoices)[anchor.approvalId]) { ask, approve, note in
                    model.decide(ask, approve: approve, note: note, remember: false, thread: thread)
                }
            }
        case .work(let fold):
            WorkFoldView(fold: fold, row: { AnyView(self.row($0)) })
        case .ended(let id, let status, let detail):
            RunEndCard(item: id, ending: .ended(status: status, detail: detail), thread: thread, toComposer: toComposer, tell: { toast = $0 })
        case .limit(let id, let resetsAt):
            RunEndCard(item: id, ending: .limit(resetsAt: resetsAt), thread: thread, toComposer: toComposer, tell: { toast = $0 })
        }
    }

    @ViewBuilder private func deliveryLine(id: String, delivery: Delivery) -> some View {
        let key: String = String(id.dropFirst(2))
        if model.outbox.first(where: { $0.id == key })?.attachmentUpload != nil {
            AttachmentTransferLine(key: key)
        } else {
            deliveryStatus(key: key, delivery: delivery)
        }
    }

    private func deliveryStatus(key: String, delivery: Delivery) -> some View {
        HStack(spacing: Space.xs) {
            Text(deliveryWords(delivery)).textRole(.label).foregroundStyle(isRejected(delivery) ? Tone.failure : Tone.tertiary)
            if case .rejected(let failure) = delivery {
                if case .runEnded = failure {
                    Button(String(localized: "Send as a new message", comment: "Under a steer refused because its run ended")) { model.sendAsMessage(key) }.textRole(.label)
                } else {
                    Button(String(localized: "Edit", comment: "Under a refused message: puts its words back in the composer")) {
                        // The newer draft is kept: the refused words go after it, never over it (plan §13 B3).
                        Task { if let words = await model.takeBack(key) { toComposer(words) } }
                    }
                    .textRole(.label)
                    Button(String(localized: "Try again", comment: "Under a refused message: sends it again")) { model.retry(key) }.textRole(.label)
                }
            }
        }
    }

    // MARK: The bottom: capsule, dock or composer

    @ViewBuilder private func bottom(_ items: [TranscriptItem]) -> some View {
        let entries: [DockEntry] = dock
        VStack(alignment: .leading, spacing: Space.xs) {
            FloatingWorkingControl(
                summary: WorkingSummary(
                    // A run that simply works or starts has no segment (item 2105): the live line says it.
                    status: model.visibleLink == nil && capsuleStatus == .waitingOnYou ? .waitingOnYou : nil,
                    activity: model.visibleLink == nil ? activityWords : nil,
                    since: activityWords == nil ? activeRun.map { Date(timeIntervalSince1970: $0.createdAt) } ?? startingSince : nil,
                    // The chat's queue on the Mac, which the segment's sheet lists; the phone's own messages still to go
                    // say so under their bubbles ("Pending", "Waiting for the link"), item 1931.
                    queued: view?.queue.messages.count ?? 0,
                    helpersDone: newestRunHelpers.filter { !helperState($0.status).isLive }.count, helpersTotal: newestRunHelpers.count,
                    plan: newestPlan(items).map(PlanProgress.init(steps:)),
                    link: model.visibleLink, tasks: openTaskCount(view?.tasks), chats: chatsAttention),
                showsScrollToBottom: showsJump, openStatus: { panel = .inspector },
                openPlan: { panel = .plan }, openQueue: { panel = .queue }, openHelpers: { panel = .agents }, openTasks: { panel = .tasks },
                openChats: { panel = .chats },
                scrollToBottom: {
                    pinned = true
                    withAnimation { position.scrollTo(edge: .bottom) }
                }
            )
            .frame(maxWidth: .infinity, alignment: .center)
            if !entries.isEmpty {
                AskDock(
                    entries: entries,
                    actor: botChat?.record.name ?? String(localized: "Dot", comment: "The assistant's name in a chat's subtitle"),
                    actions: AskDockActions(
                        decide: { ask, approve, note, remember in model.decide(ask, approve: approve, note: note, remember: remember, thread: thread) },
                        giveSecret: { ask, value in model.giveSecret(ask, value: value) },
                        giveSecrets: { ask, answers in model.giveSecrets(ask, answers: answers) },
                        dismiss: { id in dismissedAsks.insert(id) },
                        stop: activeRun == nil ? nil : { stop() }),
                    folded: $dockFolded)
            }
            if entries.isEmpty || dockFolded {
                ChatComposerBar(
                    thread: thread, composer: composer, attachments: $attachments, quote: $quoted,
                    placeholder: model.startingChats[thread] != nil
                        ? String(localized: "Starting the chat…", comment: "Placeholder of the composer while a new chat waits for the Mac to name it")
                        : activeRun == nil && startingSince == nil
                        ? botChat.map { chat in
                            chat.team == nil
                                ? askPlaceholder(chat.record.name)
                                : String(localized: "Message the team", comment: "Group chat: the placeholder of the new chat's box")
                        } ?? String(localized: "Message Dot", comment: "Placeholder of the composer")
                        : followUp == .queue
                            ? String(localized: "Queue a message", comment: "Placeholder of the composer while a run works and follow-ups queue")
                            : String(localized: "Tell the running task", comment: "Placeholder of the composer while a run works and follow-ups steer"),
                    // A chat the daemon has not named yet takes no message (item 2025): the words wait in the field for
                    // the second or two it takes, then go.
                    named: model.startingChats[thread] == nil, runActive: activeRun != nil && !stopping, followUp: followUp,
                    perform: perform, choice: currentModel, openSettings: { panel = .model },
                    suggestions: ComposerSuggestions(sections: { trigger in
                        pickerSections(trigger, commands: composerCommands(), catalog: catalog, limit: 8)
                    }),
                    cancelEdit: cancelEdit, disabled: chat?.freshness == .deleted || keepingMessage)
            }
        }
        .frame(maxWidth: proseWidth)
        .frame(maxWidth: .infinity)
        .padding(.horizontal, Space.s)
        .padding(.bottom, Space.xs)
    }

    /// When the owner's newest message went out, while it has not started a run yet (item 1919): the stream and the pill
    /// move at once instead of waiting 10-15 s for the run's first event. `nil` once a run works, while the message only
    /// waits for the link or behind a held queue, and when it was refused (its bubble says why).
    private var startingSince: Date? {
        guard activeRun == nil, let newest = model.pending(in: thread).last else { return nil }
        switch newest.delivery {
        case .sending, .delivered, .queued: return Date(timeIntervalSince1970: newest.at)
        default: return nil
        }
    }

    private var capsuleStatus: ChatStatus? {
        if startingSince != nil { return .working }
        if stopping, activeRun != nil { return nil }
        switch phase {
        case .working: return .working
        case .starting: return .starting
        case .waitingOnYou: return .waitingOnYou
        default: return nil
        }
    }

    // MARK: Doings

    /// Puts a message's words in the composer as the quote of the next message.
    private func quoteMessage(_ words: String) {
        quoted = quoteOf(words)
    }

    private func perform(_ action: ComposerAction) {
        switch action {
        case .stop:
            stop()
        case .confirmEdit:
            confirmEdit()
        case .send, .queue, .steer:
            let typed: String = composer.text.trimmingCharacters(in: .whitespacesAndNewlines)
            let files: [OutgoingAttachment] = attachments.compactMap(\.outgoing)
            guard !keepingMessage, files.count == attachments.count, !typed.isEmpty || !files.isEmpty else { return }
            // A command the composer does itself (PLAN §22) leaves the draft only once it is done or understood.
            switch composerCommand(typed) {
            case .stop:
                composer.text = ""
                stop()
                return
            case .model:
                composer.text = ""
                panel = .model
                return
            case .loopHow:
                toast = ToastMessage(id: UUID(), text: String(localized: "Ask again every so often: /loop 30m <message>", comment: "Composer command: what /loop does"), systemImage: "info.circle", actionTitle: nil)
                return
            case .aside(let question):
                guard let run = ownRuns.last else { break }
                composer.text = ""
                Task { aside = SideAnswer(question: question, answer: await model.aside(run: run.id, question: question)) }
                return
            case .loop(let every, let text):
                guard let run = ownRuns.last else { break }
                composer.text = ""
                Task {
                    if let problem = await model.loop(run: run.id, every: every, text: text) {
                        toast = ToastMessage(id: UUID(), text: String(localized: "The loop was not made: \(problem)", comment: "Composer: /loop failed; the argument is why"), systemImage: "exclamationmark.triangle", actionTitle: nil)
                        composer.text = typed
                        return
                    }
                    await model.send(text, thread: thread, steerInto: nil, files: files, picks: .none)
                }
                attachments = []
                return
            case .message:
                break
            }
            let (words, typedPicks): (String, MessagePicks) = messagePicks(typed, catalog: catalog)
            let choices: ChatChoices = chatChoices
            // A chat writes no plan (the web hides plan first for it); the choice for one message is the armed one, else a
            // word of the message's (item 259), when the model offers it.
            let picks: MessagePicks = MessagePicks(
                skills: typedPicks.skills, accounts: typedPicks.accounts, planFirst: choices.mode != "chat" && (typedPicks.planFirst || planFirst),
                once: messageOnce(armed: once, typed: words, efforts: chosenEfforts(choices)))
            let run: String? = action == .steer ? activeRun?.id : nil
            keepingMessage = true
            Task {
                defer { keepingMessage = false }
                let text: String = quotedWords(words.isEmpty && !files.isEmpty ? attachmentMessage() : words, quote: quoted)
                guard let key = await model.send(text, thread: thread, steerInto: run, files: files, picks: picks) else {
                    toast = ToastMessage(id: UUID(), text: messageStorageFailure(), systemImage: "exclamationmark.triangle", actionTitle: nil)
                    return
                }
                model.keepSentFiles(key, attachments)
                // A steer carries no picks, so plan first and the choice for one message wait for a subsequent message.
                if run == nil {
                    planFirst = false
                    once = nil
                }
                composer.text = ""
                quoted = nil
                attachments = []
                model.keep(draft: "", of: thread)
                UIImpactFeedbackGenerator(style: .light).impactOccurred()
            }
        }
    }

    /// What the pickers offer (PLAN §22): the daemon's skills, agents, teams and accounts, the other chats, this chat's
    /// changed files.
    private var catalog: ComposerCatalog {
        ComposerCatalog(
            skills: skillItems(model.palette?.skills ?? []),
            prompts: mcpStarterItems(model.palette?.prompts ?? []),
            agents: model.agents.map { PickerItem(kind: .agent, token: "@" + $0.record.name.replacingOccurrences(of: " ", with: "-"), name: $0.record.name, detail: shownRole($0.record)) },
            teams: model.teams.map { PickerItem(kind: .team, token: "@" + $0.record.name.replacingOccurrences(of: " ", with: "-"), name: $0.record.name, detail: "") },
            chats: model.list.ordered.filter { $0.summary.id != thread }.prefix(30).map { row in
                PickerItem(kind: .chat, token: "@\"" + row.summary.title + "\"", name: row.summary.title, detail: rowTime(row.summary.latestCreatedAt, now: .now))
            },
            accounts: accountItems(model.palette?.accounts ?? []),
            files: (changedFiles?.files ?? []).map { PickerItem(kind: .file, token: "#" + $0.path, name: $0.path, detail: "+\($0.added) −\($0.removed)") })
    }

    /// Stops the run at work; while the chat has tasks, every task of it (the owner's decision, item 2013: each row of
    /// the tasks sheet stops one).
    private func stop() {
        if let tasks = view?.tasks, hasTasks(tasks) {
            stopping = activeRun != nil
            model.perform(.stopChat(thread: tasks.chatId))
            return
        }
        guard let run = activeRun else { return }
        stopping = true
        model.perform(.stop(run: run.id, thread: thread))
    }

    /// Opens a task's thread: nothing for this screen's own, back for the chat that pushed it, else pushed.
    private func openTask(_ task: String) {
        panel = nil
        if task == thread { return }
        if task == pushedFrom {
            dismiss()
            return
        }
        openedTask = task
    }

    /// The reactions a held answer offers (item 2449): those on it and a press's, where the daemon takes one on it.
    private func focusReactions(of answer: String) -> FocusReactions? {
        guard let target = chat.flatMap({ reactionTarget(of: answer, in: $0) }) else { return nil }
        return FocusReactions(
            on: Set((view?.reactions ?? []).filter { $0.runId == target.run && $0.message == target.message }.map(\.reaction)),
            toggle: { reaction in react(reaction, target: target) })
    }

    private func react(_ reaction: ReactionKind, target: (run: String, message: String)) {
        let on: Bool = !(view?.reactions ?? []).contains { $0.runId == target.run && $0.message == target.message && $0.reaction == reaction.rawValue }
        model.perform(.react(run: target.run, thread: thread, message: target.message, reaction: reaction.rawValue, on: on))
        if on {
            toast = ToastMessage(id: UUID(), text: reaction.meaning, systemImage: "checkmark", actionTitle: nil)
        }
    }

    /// Words a message action hands back (Edit from here, a Retry that could not send): after the newer draft, never
    /// over it (plan §13 B3).
    private func toComposer(_ words: String) {
        composer.text = composer.text.isEmpty ? words : composer.text + "\n" + words
        // Kept at once also while an ask stands in the composer's place, where the composer that keeps its words is not drawn.
        if composer.edit == nil { model.keep(draft: composer.text, of: thread) }
    }

    // MARK: The queue's edit (§20)

    func beginEdit(_ message: QueuedMessageView) {
        composer.edit = QueueEdit(message: message, liveDraft: composer.text)
        panel = nil
    }

    private func cancelEdit() {
        guard let edit = composer.edit else { return }
        composer.text = edit.liveDraft
        composer.edit = nil
    }

    private func confirmEdit() {
        guard let edit = composer.edit, let view else { return }
        switch confirm(edit, queue: view.queue) {
        case .save(let message, let text):
            model.perform(.editQueued(thread: thread, message: message, text: text, attachments: nil))
            composer.text = edit.liveDraft
        case .unchanged, .empty:
            composer.text = edit.liveDraft
        case .gone(let text):
            // The message started meanwhile: the words stay in the composer as a new message.
            composer.text = text
            toast = ToastMessage(
                id: UUID(), text: String(localized: "That message already started; your words stay here", comment: "Toast: a queued message being edited left the queue"),
                systemImage: "info.circle", actionTitle: nil)
        }
        composer.edit = nil
    }

    // MARK: The model chip

    /// What the chip shows: the chat's choices as the sheet reads them (a model left out is the daemon's main, a level
    /// left out is the model's default), so the chip and the sheet never differ.
    private var currentModel: ModelChoice? {
        let choices: ChatChoices = chatChoices
        guard let ref = effectiveModel(choices, defaultRef: model.chatDefaults?.model) else { return nil }
        return ModelChoice(
            ref: ref, label: model.modelLabel(ref), mode: ChatModeChoice.of(choices), effort: choices.effort, once: once, fast: choices.speed == "fast")
    }

    /// The reasoning levels of the model the next follow-up runs on (`[]` until the models are read).
    private func chosenEfforts(_ choices: ChatChoices) -> [String] {
        let ref: String? = effectiveModel(choices, defaultRef: model.chatDefaults?.model)
        return model.models.flatMap(\.models).first { $0.ref == ref }?.efforts ?? []
    }

    /// The chat's choices as its next follow-up starts with them (`followUpChoices`).
    private var chatChoices: ChatChoices {
        followUpChoices(kept: view?.newest?.choices, runs: view?.runs ?? [], helperRunIds: view?.helpers.map(\.runId) ?? [])
    }

    private func keep(_ settings: ChatSettingsDraft) {
        if settings.choices != chatChoices { model.perform(.choices(thread: thread, choices: settings.choices)) }
        planFirst = settings.planFirst
        once = settings.once
        panel = nil
    }

    // MARK: Header

    /// A bot's header in a bot's chat, the plain chat's otherwise.
    @ToolbarContentBuilder private var chrome: some ToolbarContent {
        if let botChat {
            BotHeader(
                chat: botChat,
                alive: capsuleStatus == .working || capsuleStatus == .starting,
                find: {
                    findIndex = 0
                    finding = ""
                }, library: { panel = .files })
        } else {
            header
        }
    }

    @ToolbarContentBuilder private var header: some ToolbarContent {
        ToolbarItemGroup(placement: .topBarTrailing) {
            Button(String(localized: "Changes and files", comment: "Chat header quick panel: what the run changed"), systemImage: "folder") { panel = .inspector }
            Button(String(localized: "Agents", comment: "Chat header quick panel: the chat's helpers"), systemImage: "person.2") { panel = .agents }
        }
    }

    /// Whether the subtitle says the link: only a refused key or an old Dot, which no wait mends. Offline and an
    /// unreachable Mac are the capsule's once they last; syncing and reconnecting show nowhere (the owner's report of
    /// 2026-11-27).
    private var subtitleSaysTheLink: Bool {
        switch model.transport {
        case .keyRefused, .daemonTooOld: true
        case .offline, .reconnecting, .connecting, .up: false
        }
    }

    private var subtitle: String {
        if subtitleSaysTheLink, let chat, let line = freshnessLine(
            freshness: chat.freshness, transport: model.transport, savedAt: model.savedAt[thread], workingAt: model.workingAt[thread], now: .now)
        {
            return line
        }
        if stopping, activeRun != nil { return String(localized: "Stopping…", comment: "Helper state: the owner pressed Stop and it has not ended yet") }
        switch phase {
        case .waitingOnYou: return ChatStatus.waitingOnYou.word
        // The clock is the capsule's, which ticks on its own; a title drawn with the screen would freeze between events.
        case .working: return ChatStatus.working.word
        case .starting: return ChatStatus.starting.word
        case .failed: return ChatStatus.failed.word
        default:
            let who: String = view?.thread.agentId ?? String(localized: "Dot", comment: "The assistant's name in a chat's subtitle")
            return [who, model.macName].compactMap { $0 }.joined(separator: " · ")
        }
    }

    /// The capsule's words in place of "Working" (item 1880, the owner's reference app): "Waiting for N helpers" only while
    /// the main run has stopped and every open call of its step waits on a helper (`waitsOnHelpers`, the owner's report of
    /// 2026-11-27; N the helpers it still waits for); `nil` while it works itself, even with helpers at work beside it,
    /// which the capsule says as "Working" with the turn's clock and the helpers' own segment.
    private var activityWords: String? {
        guard capsuleStatus == .working, let run = activeRun, let chat, waitsOnHelpers(of: chat, run: run.id) else { return nil }
        let waited: Int = newestRunHelpers.filter { helperState($0.status).isLive && $0.blocking }.count
        guard waited > 0 else { return nil }
        return String(localized: "Waiting for \(waited) helpers", comment: "Capsule: the run waits for its helpers; the argument is how many still work")
    }

    /// The plan of the chat's newest run, live as its steps are done; `nil` when that run keeps none. Zen filters the
    /// plan out of its transcript, and the pill is its only place, so it is read from a transcript of every row.
    private func newestPlan(_ items: [TranscriptItem]) -> [PlanStep]? {
        guard let run = ownRuns.last else { return nil }
        return plan(of: run.id, in: mode == .zen ? transcript(in: .showAll) : items)
    }

    /// What the Chats button counts (item 2722): how many of the bot's other chats work, wait on the owner or are unread;
    /// `nil` when this chat is not the open chat of a bot's screen, or the bot has no other chat to go to.
    private var chatsAttention: Int? {
        guard let chatSwitch, chatSwitch.open == thread, chatSwitch.chats.count >= 2 else { return nil }
        return otherChatsAttention(chatSwitch.chats)
    }

    @ViewBuilder private func sheet(_ panel: ChatPanel) -> some View {
        switch panel {
        case .plan:
            // The plan as its run left it: a step in progress when the run failed or was stopped says so.
            let end: PlanEnd = PlanEnd(runStatus: ownRuns.last?.status)
            PlanSheet(steps: planAtEnd(newestPlan(built.items) ?? [], end: end), end: end)
                .fittedInspectorSheet(title: String(localized: "Plan", comment: "Inspector section: the run's plan"), close: { self.panel = nil })
        case .agents:
            LiveAgentsSheet(thread: thread, close: { self.panel = nil })
        case .background:
            BackgroundWorkSheet(
                items: (view?.background ?? []).map { work in
                    BackgroundWork(id: work.id, title: work.title, kind: work.kind == "command" ? .command : work.kind == "loop" ? .loop : .subagent)
                }, close: { self.panel = nil })
        case .tasks:
            TasksSheet(thread: thread, open: { openTask($0) }, close: { self.panel = nil })
        case .chats:
            if let chatSwitch, chatSwitch.open == thread {
                BotChatsSheet(chatSwitch: chatSwitch, close: { self.panel = nil })
            }
        case .queue:
            QueueSheet(thread: thread, edit: { beginEdit($0) }, close: { self.panel = nil })
        case .inspector, .files, .screen:
            RunInspector(thread: thread, close: { self.panel = nil })
        case .model:
            ChatSettingsSheet(
                initial: ChatSettingsDraft(choices: chatChoices, planFirst: planFirst, once: once), providers: model.models, defaults: model.chatDefaults,
                problem: model.modelsProblem, retry: { Task { await model.loadModels() } },
                confirm: { keep($0) }, cancel: { self.panel = nil })
        }
    }

    private func isRejected(_ delivery: Delivery) -> Bool {
        if case .rejected = delivery { return true }
        return false
    }

    private var proseWidth: CGFloat? {
        guard sizeClass == .regular else { return nil }
        return ProseColumn.width(charactersPerLine: ReadingWidth.current(readingWidthRaw).charactersPerLine, font: ProseColumn.bodyFont(dynamicTypeSize))
    }
}

/// A transcript as the stream draws it, at its top and inside each folded run: no plan (the chip beside the capsule,
/// item 1880). The helpers are rows of the stream again (item 1909). Pure.
func streamItems(_ items: [TranscriptItem]) -> [TranscriptItem] {
    items.compactMap { item in
        switch item {
        case .plan: return nil
        case .work(let fold):
            return .work(WorkFold(id: fold.id, seconds: fold.seconds, tally: fold.tally, items: streamItems(fold.items), startsOpen: fold.startsOpen))
        default: return item
        }
    }
}

/// The plan a run keeps, from the transcript, a folded run's included; `nil` when it keeps none. Pure.
func plan(of run: String, in items: [TranscriptItem]) -> [PlanStep]? {
    for item in items.reversed() {
        switch item {
        case .plan(let id, let steps) where id == "plan:\(run)": return steps
        case .work(let fold):
            if let steps = plan(of: run, in: fold.items) { return steps }
        default: continue
        }
    }
    return nil
}

/// A side question and the run's answer (`/btw`).
struct SideAnswer: Identifiable, Equatable {
    let question: String
    let answer: String
    var id: String { question + answer }
}

/// The lists the composer's pickers read (the daemon's palette, this chat's changed files) and the side answer's alert.
private struct ComposerLists: ViewModifier {
    let thread: String
    let lastRun: String?
    @Binding var changedFiles: RunChanges?
    @Binding var aside: SideAnswer?
    @Environment(AppModel.self) private var model: AppModel

    func body(content: Content) -> some View {
        content
            .task { await model.loadPalette() }
            .task(id: lastRun) {
                if let lastRun { changedFiles = await model.changes(of: lastRun) }
            }
            .alert(
                String(localized: "Side answer", comment: "Title of the alert with a /btw answer"),
                isPresented: Binding(get: { aside != nil }, set: { if !$0 { aside = nil } }), presenting: aside
            ) { _ in
                Button(String(localized: "Close", comment: "Sheet toolbar: closes an inspector sheet"), role: .cancel) { aside = nil }
            } message: { answer in
                Text(verbatim: answer.question + "\n\n" + answer.answer)
            }
    }
}

/// A long chat with nothing saved opens at its end. One left on a message does not, so the saved id is the first frame.
private struct EndOpening: ViewModifier {
    let atEnd: Bool

    @ViewBuilder func body(content: Content) -> some View {
        if atEnd {
            content.defaultScrollAnchor(.bottom, for: .initialOffset)
        } else {
            content
        }
    }
}

/// A chat's helpers (owner 2026-11-27): one opened from the stream shows as the bottom sheet, as from the Agents sheet,
/// and each is noted as this chat's, so that its chat shows its steps as this one does. A modifier of its own: the
/// screen's chain of modifiers is at the edge of what the compiler checks in time.
private struct HelperChats: ViewModifier {
    let thread: String
    let helpers: [String]
    @Binding var opened: HelperChatRef?
    @Environment(AppModel.self) private var model: AppModel

    func body(content: Content) -> some View {
        content
            .sheet(item: $opened) { helper in HelperChatSheet(parent: thread, thread: helper.thread, close: { opened = nil }) }
            .onChange(of: helpers, initial: true) { _, threads in model.noteHelpers(threads, of: thread) }
    }
}

/// A chat's composer with its words (item 2633): a view of its own that alone reads the words, so that a key the owner
/// types draws the composer and not the chat screen with its transcript (the Engineering team's chat built its 20 runs
/// again on every key). The words go to the chat's kept draft as they change; a queued message being edited takes them
/// while it is.
private struct ChatComposerBar: View {
    let thread: String
    let composer: ComposerDraft
    @Binding var attachments: [ComposerAttachment]
    @Binding var quote: String?
    let placeholder: String
    /// Whether the Mac has named the chat (a new chat takes no message until it has, item 2025).
    let named: Bool
    let runActive: Bool
    let followUp: FollowUp
    let perform: (ComposerAction) -> Void
    let choice: ModelChoice?
    let openSettings: () -> Void
    let suggestions: ComposerSuggestions
    let cancelEdit: () -> Void
    let disabled: Bool
    @Environment(AppModel.self) private var model: AppModel

    var body: some View {
        let words: String = composer.edit?.text ?? composer.text
        if composer.edit != nil { EditingQueuedBar(cancel: cancelEdit) }
        ComposerView(
            text: TypeMeter.metered(
                Binding(
                    get: { composer.edit?.text ?? composer.text },
                    set: { typed in
                        if composer.edit != nil {
                            composer.edit?.text = typed
                        } else {
                            composer.text = typed
                        }
                    })),
            attachments: $attachments,
            quote: $quote,
            placeholder: placeholder,
            buttons: composerButtons(
                hasContent: named && (!words.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty || !attachments.isEmpty),
                runActive: runActive, followUp: followUp, editing: composer.edit != nil),
            perform: perform,
            model: choice, openSettings: openSettings,
            suggestions: suggestions
        )
        .disabled(disabled)
        .environment(\.talkThread, named ? thread : nil)
        .onChange(of: composer.text) { _, typed in if composer.edit == nil { model.keep(draft: typed, of: thread) } }
    }
}
