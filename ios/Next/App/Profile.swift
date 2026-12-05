import DotEngine
import SwiftUI

// One profile for a bot and a group chat (item 2289). A bot's profile and a team's page had grown apart: the bot's held
// its work, its routines, its model, its activity and its notifications, the team's a title, its bots and its chats (the
// owner's report of 2026-12-01: "why are they different, why have we no standard?"). `ProfileLayout` holds the order and
// the look of every section, so that the two screens cannot drift again:
//
//   header (face, name, one line, Edit) · notices · Library + Computer · Work · Configure · Notifications · Chats
//
// then what is only one of them's (Dot's Mac, an agent's instructions). `BotProfile` and `GroupProfile` fill it.

/// The height of a profile's face: a bot's, and the overlapping faces of a group chat's bots.
let profileFaceSize: CGFloat = 96

/// The statuses of a chat whose run is at work (queued, running or ending): a chat that only waits on the owner is not.
private let workingStatuses: Set<String> = ["queued", "running", "ending"]

/// Whether one of `chats` has a run at work.
func chatsAreWorking(_ chats: [ThreadSummary]) -> Bool {
    chats.contains { workingStatuses.contains($0.latestStatus) }
}

/// "2 on": how many of a profile's routines are switched on.
func routinesOnWords(_ schedules: [ScheduleView]) -> String {
    let on: Int = schedules.filter { $0.record.enabled }.count
    return String(localized: "\(on) on", comment: "Bot profile: how many of its routines are switched on")
}

/// The first row of a profile's Chats (items 2609 and 2650).
enum ProfileStart {
    /// A bot's or a group chat's Start fresh: its main chat left for an empty one; `nil` while it has none to leave.
    case startFresh((() -> Void)?)
}

/// A profile, section by section in the one order: its header, its notices, Library and Computer, Work, the Configure
/// section (`configureTitle`, its rows `configure`), the Notifications switch (the phone's own unread count, keyed by
/// `muteKey`, a bot's or a team's id), Chats (`start`, the newest three of `chats`, All chats) and `more`.
struct ProfileLayout<Face: View, Notices: View, Configure: View, AllChats: View, More: View>: View {
    let name: String
    /// The one line under the name: a bot's role, a group chat's purpose or how many bots it has; `nil` for none.
    let line: String?
    /// Opens the edit page; `nil` where the profile is not edited here (Dot's).
    let edit: (() -> Void)?
    /// Its chats, the one that moved last first: the Library is the latest's, the Computer row follows their runs.
    let chats: [ThreadSummary]
    /// The id of its main chat (items 2608 and 2650), the one it opens on: not an earlier chat; `nil` for none.
    let main: String?
    let work: ProfileWork
    let configureTitle: String
    let muteKey: String
    let notificationsFooter: String
    /// The first row of Chats: Start fresh.
    let start: ProfileStart
    /// Opens one of its chats.
    let open: (String) -> Void
    @ViewBuilder let face: () -> Face
    @ViewBuilder let notices: () -> Notices
    @ViewBuilder let configure: () -> Configure
    @ViewBuilder let allChats: () -> AllChats
    @ViewBuilder let more: () -> More

    @Environment(AppModel.self) private var model: AppModel
    @State private var library: String?
    @State private var deletingChat: ThreadSummary?
    @AppStorage(PrefKey.confirmDelete) private var confirmDelete: Bool = true

    var body: some View {
        header
        notices()
        places
        BotWorkSection(work: work)
        GroupedSection(header: configureTitle, footer: nil) { configure() }
        GroupedSection(header: nil, footer: notificationsFooter) {
            ToggleRow(
                systemImage: nil, title: String(localized: "Notifications", comment: "Settings row"), description: nil,
                isOn: Binding(get: { !model.mutedBots.contains(muteKey) }, set: { _ in model.toggleMute(muteKey) }))
            .accessibilityIdentifier("profile.notifications")
        }
        chatsSection
        more()
    }

    // MARK: Sections

    private var header: some View {
        VStack(spacing: Space.s) {
            face().frame(height: profileFaceSize)
            Text(name).textRole(.title).foregroundStyle(Tone.text).multilineTextAlignment(.center)
            if let line, !line.isEmpty {
                Text(line).textRole(.footnote).foregroundStyle(Tone.secondary).multilineTextAlignment(.center)
            }
            if let edit {
                Button(String(localized: "Edit", comment: "Bot profile: opens the bot's edit page"), action: edit)
                    .buttonStyle(SecondaryButtonStyle())
                    .padding(.top, Space.xs)
                    .accessibilityIdentifier("profile.edit")
            }
        }
        .frame(maxWidth: .infinity)
        .padding(.vertical, Space.s)
    }

    /// What it made and what it does on the Mac.
    private var places: some View {
        GroupedSection(header: nil, footer: nil) {
            if let latest = chats.first {
                Button { library = latest.id } label: {
                    ListRow(systemImage: "folder", title: String(localized: "Library", comment: "Bot chat menu: the files and pages this bot made"), description: nil, accessory: .chevron)
                }
                .buttonStyle(RowPressStyle())
                .accessibilityIdentifier("profile.library")
                .sheet(item: Binding(get: { library.map(LibraryChat.init) }, set: { library = $0?.id })) { chat in
                    RunInspector(thread: chat.id, close: { library = nil })
                }
            }
            ComputerRow(chats: chats)
        }
    }

    /// Start fresh and All chats (items 2609 and 2650), then Earlier chats (item 2654): the main chat is the chat screen's,
    /// so the section holds only the chats Start fresh moved aside, and is not there while there are none.
    private var chatsSection: some View {
        VStack(alignment: .leading, spacing: Space.groupedGutter) {
            GroupedSection(header: String(localized: "Chats", comment: "Title of the chat list"), footer: nil) {
                switch start {
                case .startFresh(let action):
                    // A bot and a group chat have one chat (items 2609 and 2650): Start fresh leaves it for an empty one,
                    // there while it has one to leave.
                    Button { action?() } label: {
                        ListRow(
                            systemImage: "plus.bubble",
                            title: String(localized: "Start fresh", comment: "Bot chat menu: leaves the bot's one chat for an empty one; the old chat stays in its chats"),
                            description: nil, accessory: .none)
                    }
                    .buttonStyle(RowPressStyle())
                    .disabled(action == nil)
                    .accessibilityIdentifier("profile.chatsStart")
                }
                if chats.isEmpty {
                    ListRow(systemImage: nil, title: String(localized: "No chat yet", comment: "Home: a bot that has no chat"), description: nil, accessory: .none)
                } else {
                    NavigationRow(
                        systemImage: "bubble.left.and.bubble.right", title: String(localized: "All chats", comment: "Bot profile: opens every chat of the bot"),
                        description: nil, detail: nil, destination: allChats)
                    .accessibilityIdentifier("profile.allChats")
                }
            }
            // The newest three, but those the owner hid (item 2465, under All chats' Hidden row); every chat on its own
            // page.
            let pending: [String: Bool] = model.hidesOnTheirWay
            let earlier: [ThreadSummary] = Array(earlierChats(chats, main: main).filter { !isHidden($0, pending: pending) || $0.latestStatus == "blocked" }.prefix(3))
            if !earlier.isEmpty {
                GroupedSection(header: String(localized: "Earlier chats", comment: "Bot profile: the chats Start fresh moved aside (item 2654)"), footer: nil) {
                    ForEach(earlier, id: \.id) { chat in chatRow(chat) }
                }
            }
        }
        .confirmationDialog(
            String(localized: "Delete this chat with everything it holds?", comment: "Confirmation of deleting a chat"),
            isPresented: Binding(get: { deletingChat != nil }, set: { if !$0 { deletingChat = nil } }), titleVisibility: .visible
        ) {
            Button(String(localized: "Delete", comment: "Confirmation button that deletes a chat"), role: .destructive) {
                if let chat = deletingChat { model.perform(.delete(thread: chat.id)) }
                deletingChat = nil
            }
        }
    }

    private func chatRow(_ chat: ThreadSummary) -> some View {
        Button { open(chat.id) } label: {
            ListRow(
                systemImage: chat.pinnedAt != nil ? "pin" : nil, title: chat.title, description: chat.lastMessage.isEmpty ? nil : chat.lastMessage,
                accessory: .detail(rowTime(chat.updatedAt, now: .now)))
        }
        .buttonStyle(RowPressStyle())
        .accessibilityIdentifier("profile.chat")
        .contextMenu {
            Button(
                chat.pinnedAt != nil
                    ? String(localized: "Unpin", comment: "Swipe and context action on a pinned chat")
                    : String(localized: "Pin", comment: "Swipe and context action: keeps a chat at the top"),
                systemImage: chat.pinnedAt != nil ? "pin.slash" : "pin"
            ) { model.perform(.pin(thread: chat.id, pinned: chat.pinnedAt == nil)) }
            Button(String(localized: "Delete…", comment: "Context menu of a chat: asks before deleting"), systemImage: "trash", role: .destructive) {
                // Deletes at once when the owner turned the confirmation off (Settings › General › Confirmations).
                if confirmDelete { deletingChat = chat } else { model.perform(.delete(thread: chat.id)) }
            }
        }
    }
}

/// A chat whose library is open.
private struct LibraryChat: Identifiable {
    let id: String
}

// MARK: Computer

/// The profile's Computer row (item 1963): "Working" while a run of one of its chats works, else "Idle". A tap opens what
/// it does on the Mac: the live picture of the run's browser or desktop with Take over, when one of the chats is following
/// a run that uses them, else the Mac's own screen. A group chat's runs are Dot's, leading its team, on the same Mac.
struct ComputerRow: View {
    let chats: [ThreadSummary]
    @Environment(AppModel.self) private var model: AppModel
    @State private var live: LiveCover?
    @State private var watching: Bool = false

    var body: some View {
        Button(action: open) {
            ListRow(
                systemImage: "desktopcomputer", title: String(localized: "Computer", comment: "Bot profile: what the bot does on the Mac"), description: nil,
                accessory: .detailAndChevron(
                    chatsAreWorking(chats)
                        ? String(localized: "Working", comment: "Bot profile: the bot has a run at work")
                        : String(localized: "Idle", comment: "Bot profile: the bot has no run at work")))
        }
        .buttonStyle(RowPressStyle())
        .accessibilityIdentifier("profile.computer")
        .fullScreenCover(isPresented: $watching) { WatchMacScreen(close: { watching = false }) }
        .fullScreenCover(item: $live) { cover in
            LiveCoverScreen(follow: cover.follow, facts: cover.facts, close: { live = nil })
        }
    }

    private func open() {
        for chat in chats {
            if let facts = liveRunFacts(model.chat(chat.id), chosen: nil) {
                live = LiveCover(follow: LiveFollow(run: facts.run, surface: facts.surface), facts: facts)
                return
            }
        }
        watching = true
    }
}
