import DotEngine
import SwiftUI

// A group chat (a team's, items 610 and 2277): the chat screen under the team's own header, as a bot's chat is under the
// bot's. A chat a team leads stood among Dot's: it opened under Dot's face and name, Dot's row on the home said Working
// for it, and the team's own row said nothing (the owner's report of 2026-11-30). Dot still leads the team in it; the
// chat is the team's.

/// A team's bots' faces, overlapping, the first `most` of them: on the home's row and in a group chat's pill.
struct TeamFaces: View {
    let members: [TeamMember]
    let size: CGFloat
    let most: Int

    var body: some View {
        if members.isEmpty {
            Symbol(name: "person.3", context: .tool).foregroundStyle(Tone.secondary)
        } else {
            HStack(spacing: -size * 0.38) {
                ForEach(members.prefix(most), id: \.id) { member in BotFace(id: member.id, look: member.look, size: size) }
            }
        }
    }
}

/// A group chat with its header, its bots and chats pushed from the pill, and a new chat with the team pushed from the
/// menu. It opens on the team's latest chat, and holds the chat it showed first as a bot's screen does (item 1923); a
/// team with no chat yet shows its new chat in place.
struct GroupChatScreen: View {
    let group: GroupChat
    let route: BotRoute
    let drawsBack: Bool
    let back: () -> Void
    @Environment(AppModel.self) private var model: AppModel
    @State private var showsDetails: Bool = false
    /// A new chat with the team, pushed above its chat.
    @State private var composing: Bool = false
    /// A chat chosen among the team's chats or begun here, in place of the route's.
    @State private var chosen: String?
    /// The chat the screen showed first when the route named none, held so that a newer chat of the team never takes
    /// its place by itself.
    @State private var held: String?

    var body: some View {
        content
            .environment(\.botChat, header)
            // A destination takes the environment of the stack, not of the view that declares it: the header goes in by hand.
            .navigationDestination(isPresented: $showsDetails) {
                TeamProfile(
                    id: group.id,
                    open: { thread in
                        chosen = thread
                        showsDetails = false
                    }
                )
                .environment(\.botChat, header)
            }
            .navigationDestination(isPresented: $composing) { PushedTeamChat(team: group.id, header: header) }
            .onAppear { if chosen == nil, route.thread == nil, held == nil { held = group.latest?.summary.id } }
            // A new chat opened under its outbox key becomes the real chat, in place, once the daemon names it.
            .onChange(of: chosen.flatMap { model.startedChats[$0] }) { _, thread in if let thread { chosen = thread } }
    }

    @ViewBuilder private var content: some View {
        let shown: String? = botChatThread(
            chosen: chosen, route: route.thread, held: held, opens: group.latest?.summary.id, fresh: false,
            deleted: { model.goneChats.contains($0) || model.chat($0)?.freshness == .deleted })
        if let thread = shown {
            ChatScreen(thread: thread, initialPanel: nil, editsFirstQueued: false, find: thread == route.thread ? route.find : nil)
                .id(model.startedChats.first { $0.value == thread }?.key ?? thread)
                // The team's other chats at work, a tap away under the header, as a bot's are (item 2241).
                .environment(\.chatSwitch, ChatSwitch(open: thread, chats: botSwitchChats(group.chats, open: thread), select: { chosen = $0 }))
                .onAppear { if chosen == nil, route.thread == nil, held != thread { held = thread } }
        } else {
            TeamNewChat(id: group.id, opened: { chosen = $0 })
        }
    }

    /// What the chat shows of the team and what its header's menu does: Dot leads the team, so the words of the chat
    /// are Dot's; the pill is the team's.
    private var header: BotChat {
        BotChat(
            record: model.bots.first?.record ?? AppModel.fallbackDot, team: group.team,
            unreadOthers: unreadBots(model.bots, except: nil, muted: model.mutedBots) + unreadGroups(model.groups, except: group.id, muted: model.mutedBots), drawsBack: drawsBack,
            back: { back() }, openProfile: { showsDetails = true },
            // A team is renamed in its profile's Edit (item 2289), and shared and removed on the Mac: the menu shows none of those.
            menu: { action in if case .newChat = action { composing = true } },
            startsFresh: false)
    }
}

/// A team's empty chat (item 2225), the team read from the Mac first: its bots' faces over the composer, which takes
/// photos and files and carries the model chip and the chat's settings; the first message starts the chat with the team.
struct TeamNewChat: View {
    let id: String
    /// The chat was kept in the outbox under this key.
    let opened: (String) -> Void
    @Environment(AppModel.self) private var model: AppModel
    @Environment(\.botChat) private var botChat: BotChat?
    @State private var state: Loadable<TeamDetail> = .loading

    var body: some View {
        Group {
            if case .loaded(let team) = state {
                BotNewChat(botId: dotAgentId, team: team, opened: opened)
            } else {
                SettingsScroll(title: botChat?.team?.record.name ?? String(localized: "Group chat", comment: "Group chat: the title before its team is read")) {
                    LoadedPage(state: state, macPlace: teamsOnTheMac, retry: { Task { await load() } }) { _ in EmptyView() }
                }
                .toolbar { if let botChat { BotHeader(chat: botChat, alive: false, find: nil, library: nil) } }
            }
        }
        .task { await load() }
    }

    private func load() async {
        state = await model.read { api throws(DaemonRequestError) in try await api.team(id) }
    }
}

/// A new chat with a team, pushed from its group chat's menu or its profile as a bot's is (`PushedNewChat`): the team's
/// empty chat until the first message, then, in the same screen, the chat that message starts.
struct PushedTeamChat: View {
    let team: String
    /// The group chat's header of the chat it is pushed from (a destination does not inherit it); `nil` from a profile
    /// opened outside its group chat (Settings › Agents).
    let header: BotChat?
    @Environment(AppModel.self) private var model: AppModel
    /// The outbox's key of the chat the first message started.
    @State private var started: String?

    var body: some View {
        screen
            // New chat in the menu of a chat started here is a fresh empty one, here.
            .environment(\.botChat, header.map { header in header.with(menu: { action in if case .newChat = action { started = nil } else { header.menu(action) } }) })
    }

    @ViewBuilder private var screen: some View {
        if let key = started {
            // Named by the daemon: its own id; before that the key. The screen keeps its identity across the swap.
            ChatScreen(thread: model.startedChats[key] ?? key, initialPanel: nil, editsFirstQueued: false, find: nil).id(key)
        } else {
            TeamNewChat(id: team, opened: { started = $0 })
        }
    }
}

/// A group chat's profile (`GroupProfile`), the team read from the Mac, pushed from its group chat's pill or from Settings ›
/// Agents; a chat of it opens in the screen beneath (`open`). Read again when a run starts or ends, as its chats' states
/// and its Computer row follow them.
struct TeamProfile: View {
    let id: String
    let open: (String) -> Void
    @Environment(AppModel.self) private var model: AppModel
    @State private var state: Loadable<TeamDetail> = .loading

    var body: some View {
        Group {
            if case .loaded(let team) = state {
                GroupProfile(team: team, open: open, reload: { await load() })
            } else {
                SettingsScroll(title: String(localized: "Group chat", comment: "Group chat: the title before its team is read")) {
                    LoadedPage(state: state, macPlace: teamsOnTheMac, retry: { Task { await load() } }) { _ in EmptyView() }
                }
            }
        }
        .task(id: model.heard) { await load() }
    }

    private func load() async {
        let read: Loadable<TeamDetail> = await model.read { api throws(DaemonRequestError) in try await api.team(id) }
        // A newer event cancelled this read: its failure as "unreachable" is no news, and the newer read follows.
        guard !Task.isCancelled else { return }
        state = read
    }
}
