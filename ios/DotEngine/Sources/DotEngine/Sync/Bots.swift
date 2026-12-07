import Foundation

/// A bot of the phone's home (PLAN §27, item 1881): Dot or one of the owner's agents, with the chats it wears. A chat
/// belongs to the agent whose face it wears (`actor_id`); a chat a team leads is the team's (`GroupChat`, item 2277);
/// every other chat (Dot's own, a schedule's, a code review's) belongs to Dot.
/// What the Mac says of a bot's main chat (item 2608), read with the agents (`AgentSummary.home`).
public enum BotMain: Sendable, Hashable {
    /// The agents were not read with this bot yet, or its Mac names no main chat (a Mac from before item 2608): it opens
    /// on its conversation that moved last, as before item 2608.
    case unread
    /// It has none (before its first chat, or after Start fresh): it opens on an empty chat.
    case none
    /// The id of its main chat.
    case chat(String)
}

extension BotMain {
    /// Whether the Mac has Start fresh for a team (items 2608 and 2650): a team's answer from a Mac before item 2650
    /// carries no `home`, read `.unread`, and that Mac has no `/api/teams/{id}/fresh`; one that names no chat (`.none`)
    /// or names it has. A bot's capability is `Bot.canStartFresh` (issue 1861), read from its agents' answers.
    public var canStartFresh: Bool { self != .unread }
}

public struct Bot: Sendable, Hashable, Identifiable {
    public let record: AgentRecord
    /// Its chats, the one that moved last first.
    public let chats: [ThreadRow]
    /// Its main chat (item 2608); `.unread` when the agents were not read with it and on a Mac from before it, which
    /// names no main chat (issue 1861).
    public let main: BotMain
    /// Whether the Mac has Start fresh for it (items 2608 and 2650, issue 1861): its agents' answers say it keeps main
    /// chats (`macStartsFresh`), or, before they are read, the Mac is assumed to have it. A Mac from before those items
    /// has no route for it, and the phone offers its own New chat there.
    public let canStartFresh: Bool
    /// How many of its conversations (`isConversation`) hold something the owner has not seen since it ended: the chat's
    /// own newest run, or one of its tasks' (`ThreadSummary.hasUnread`, item 2756).
    public let unread: Int
    /// How many asks wait on the owner across its chats.
    public let asks: Int
    /// What it carries and why it is overloaded (item 2067); `nil` before the agents were read.
    public let load: BotLoad?

    public var id: String { record.id }
    public var isDot: Bool { record.id == dotAgentId }
    /// Its conversation that moved last, or its chat that moved last when it has none.
    public var latest: ThreadRow? { chats.first { isConversation($0.summary) } ?? chats.first }
    /// The chat a tap on the bot opens (item 2609): its main chat; `nil` when it has none, which opens an empty chat whose
    /// first message starts it. Before the agents are read with it, the conversation that moved last.
    public var opens: ThreadRow? {
        switch main {
        case .unread: latest
        case .none: nil
        case .chat(let id): chats.first { $0.summary.id == id }
        }
    }
    /// When it last moved, for the home's order (its record's birth when it has no chat yet).
    public var movedAt: Double { chats.first?.summary.updatedAt ?? record.createdAt }

    /// Whether it carries too much (item 2067): its reasons are on its profile.
    public var overloaded: Bool { !(load?.reasons.isEmpty ?? true) }

    public init(record: AgentRecord, chats: [ThreadRow], main: BotMain, canStartFresh: Bool, unread: Int, asks: Int, load: BotLoad?) {
        self.record = record
        self.chats = chats
        self.main = main
        self.canStartFresh = canStartFresh
        self.unread = unread
        self.asks = asks
        self.load = load
    }
}

/// Whether the Mac that sent `agents` has Start fresh (items 2608 and 2650, issue 1861), read from its own answers: every
/// agent that names a home chat names it with `main_of`, the key item 2608 added. A Mac from before it names the bot's
/// newest chat (item 1233) with no `main_of`, or names no home at all, and has no route for it; that chat is not the bot's
/// main one, so the bot still opens the chat that moved last. The agents not read yet say nothing, and the Mac is assumed
/// to have it, so a current Mac never offers New chat while its list loads. A bot with no home (`home: null`) tells
/// nothing either way, and the other answers say for it.
public func macStartsFresh(_ agents: [AgentSummary]) -> Bool {
    agents.isEmpty || !agents.contains { $0.mainChat == .unmarked }
}

/// The sources of the chats Dot holds of its own work, which the web folds under sections of their own (`sidebar.js`
/// `CHANNEL_SECTIONS`): its initiative's and its schedules', the work it sends the agents, and the pre-push hook's code
/// reviews (item 1912: the hook writes one on every push, so Dot's face always wore an unread mark and a tap on it
/// opened the latest review), which the Mac lists in no list since items 2464 and 2761 (a review asks nobody).
let workSources: Set<String> = ["initiative", "schedule", "team", "review"]

/// Whether a chat is one the owner holds with the bot, not one of Dot's own work (pure).
public func isConversation(_ chat: ThreadSummary) -> Bool { !workSources.contains(chat.source) }

/// A group chat of the home (item 2277): one of the owner's teams with the chats it leads, the one that moved last
/// first. A chat a team leads wears the team as its actor (`actor_id` is the team's id). It stood among Dot's chats: a
/// group chat opened under Dot's name, Dot's row said Working for it, and the team's own row said nothing of it (the
/// owner's report of 2026-11-30).
public struct GroupChat: Sendable, Hashable, Identifiable {
    public let team: TeamSummary
    public let chats: [ThreadRow]
    /// Its main chat (item 2650), as a bot's (item 2608).
    public let main: BotMain
    /// How many of its chats hold something the owner has not seen since it ended, a task's among them (item 2756).
    public let unread: Int
    /// How many asks wait on the owner across its chats.
    public let asks: Int

    public var id: String { team.record.id }
    /// The chat that moved last; `nil` for a team with no chat yet.
    public var latest: ThreadRow? { chats.first }
    /// The chat a tap on the group opens (item 2650, as a bot's, item 2609): its main chat; `nil` when it has none, which
    /// opens an empty chat whose first message starts it. From a Mac before item 2650, the chat that moved last.
    public var opens: ThreadRow? {
        switch main {
        case .unread: latest
        case .none: nil
        case .chat(let id): chats.first { $0.summary.id == id }
        }
    }

    public init(team: TeamSummary, chats: [ThreadRow], main: BotMain, unread: Int, asks: Int) {
        self.team = team
        self.chats = chats
        self.main = main
        self.unread = unread
        self.asks = asks
    }
}

/// The owner's group chats, those `pinned` names first in its order (item 2326: a group is pinned by its team's id, as a
/// bot is by its own), then the others in the order of `teams` (`GET /api/teams`); each with the chats of `rows` it
/// leads but those `gone` names (pure). `rows` holds only the newest chats the list read; a team's older chats are on
/// its page, but its main chat (`TeamSummary.home`, item 2650), which stands among its chats however many are newer,
/// unless `gone` names it, and is the chat it opens on (`main`).
public func groupChats(teams: [TeamSummary], rows: [ThreadRow], gone: Set<String>, pinned: [String]) -> [GroupChat] {
    var led: [String: [ThreadRow]] = [:]
    for row in rows where !gone.contains(row.summary.id) {
        if let actor = row.summary.actorId { led[actor, default: []].append(row) }
    }
    let groups: [GroupChat] = teams.map { team in
        var held: [ThreadRow] = led[team.record.id] ?? []
        if let home = team.home, !gone.contains(home.id), !held.contains(where: { $0.summary.id == home.id }) {
            // `GET /api/teams` counts no asks: a home whose run is blocked waits on the owner, as the list says of it.
            held.append(ThreadRow(summary: home, revision: 0, asks: home.latestStatus == "blocked" ? 1 : 0, helpers: nil, background: nil))
        }
        let chats: [ThreadRow] = held.sorted { $0.summary.updatedAt > $1.summary.updatedAt }
        // A main chat deleted here meanwhile is none.
        let main: BotMain = if case .chat(let id) = team.main, gone.contains(id) { .none } else { team.main }
        return GroupChat(team: team, chats: chats, main: main, unread: chats.filter(\.summary.hasUnread).count, asks: chats.reduce(0) { $0 + $1.asks })
    }
    let rank: [String: Int] = Dictionary(pinned.enumerated().map { ($1, $0) }, uniquingKeysWith: { first, _ in first })
    let held: [GroupChat] = groups.filter { rank[$0.id] != nil }.sorted { (rank[$0.id] ?? 0) < (rank[$1.id] ?? 0) }
    return held + groups.filter { rank[$0.id] == nil }
}

/// Dot first, then pinned rows in the owner's pin order, then rows needing attention, then the rest.
/// Within an unpinned tier, latest activity first, with the id breaking ties (same rule as sidebotwords.js).
public func orderedChatIDs(bots: [Bot], groups: [GroupChat], pinned: [String]) -> [String] {
    typealias Entry = (id: String, attention: Bool, at: Double)
    let rank: [String: Int] = Dictionary(pinned.enumerated().map { ($1, $0) }, uniquingKeysWith: { first, _ in first })
    let botEntries: [Entry] = bots.map { bot in
        let state: RowState = botState(bot)
        return (bot.id, bot.unread > 0 || state == .needsYou || state.isLive, bot.movedAt)
    }
    let groupEntries: [Entry] = groups.map { group in
        let state: RowState = groupState(group)
        // A group with no chat yet stands where its team was made, as a bot with none does.
        let at: Double = max(
            group.latest?.summary.updatedAt ?? 0, group.team.latest?.updatedAt ?? 0, group.team.record.createdAt ?? 0)
        return (group.id, group.unread > 0 || state == .needsYou || state.isLive, at)
    }
    return (botEntries + groupEntries).sorted { left, right in
        if left.id == dotAgentId || right.id == dotAgentId { return left.id == dotAgentId && right.id != dotAgentId }
        switch (rank[left.id], rank[right.id]) {
        case (let l?, let r?): return l < r
        case (.some, nil): return true
        case (nil, .some): return false
        case (nil, nil): break
        }
        if left.attention != right.attention { return left.attention }
        if left.at != right.at { return left.at > right.at }
        return left.id.utf8.lexicographicallyPrecedes(right.id.utf8)
    }.map(\.id)
}

/// How many group chats other than `current` have something unread or waiting on the owner, muted ones aside (pure):
/// counted with the bots' in a chat's "‹ N". A group is muted by its team's id, as a bot is by its own (item 2289).
public func unreadGroups(_ groups: [GroupChat], except current: String?, muted: Set<String>) -> Int {
    groups.filter { $0.id != current && !muted.contains($0.id) && ($0.unread > 0 || $0.asks > 0) }.count
}

/// The bots of the home: Dot first, then the agents, pinned ones first (in the order `pinned` lists them), then the
/// one that moved last. `agents` is `GET /api/agents` (Dot first); with no Dot among them (not read yet), Dot is drawn
/// from `fallbackDot` so its chats are never lost. `rows` holds only the newest chats the list read (the daemon's
/// window); a bot's home chat (`AgentSummary.home`, its main chat since item 2608, found however many chats are newer)
/// stands among its chats when the window left it out, unless `gone` names it, and is the chat the bot opens on (`main`). A chat one of `teams` leads (the ids of the owner's teams) is no bot's:
/// it stands in its group chat (`groupChats`, item 2277).
public func bots(
    agents: [AgentSummary], rows: [ThreadRow], pinned: [String], fallbackDot: AgentRecord, gone: Set<String>, teams: Set<String>
) -> [Bot] {
    let dotRecord: AgentRecord = agents.first { $0.record.id == dotAgentId }?.record ?? fallbackDot
    let others: [AgentRecord] = agents.map(\.record).filter { $0.id != dotAgentId }
    let known: Set<String> = Set(others.map(\.id))
    var byBot: [String: [ThreadRow]] = [:]
    for row in rows {
        if let actor = row.summary.actorId, teams.contains(actor) { continue }
        let owner: String = row.summary.actorId.flatMap { known.contains($0) ? $0 : nil } ?? dotAgentId
        byBot[owner, default: []].append(row)
    }
    let homes: [String: ThreadSummary] = Dictionary(
        agents.compactMap { summary in summary.home.map { (summary.record.id, $0) } }, uniquingKeysWith: { first, _ in first })
    // The bots the agents were read with: what they say of each one's main chat is known.
    let read: Set<String> = Set(agents.map(\.record.id))
    let loads: [String: BotLoad] = Dictionary(
        agents.compactMap { summary in summary.load.map { (summary.record.id, $0) } }, uniquingKeysWith: { first, _ in first })
    // What each answer says of the Mac's main chats, and whether that Mac has Start fresh (issue 1861).
    let answers: [String: MacMainChat] = Dictionary(
        agents.map { ($0.record.id, $0.mainChat) }, uniquingKeysWith: { first, _ in first })
    let startsFresh: Bool = macStartsFresh(agents)
    func bot(_ record: AgentRecord) -> Bot {
        var held: [ThreadRow] = byBot[record.id] ?? []
        // A home read with the agents is dropped once it went (deleted here, on the Mac or on another phone) or is going
        // (item 1965: Dot's profile still listed a chat the owner had deleted).
        if let home = homes[record.id], !gone.contains(home.id), !held.contains(where: { $0.summary.id == home.id }) {
            // `GET /api/agents` counts no asks: a home whose run is blocked waits on the owner, as the list says of it.
            held.append(ThreadRow(summary: home, revision: 0, asks: home.latestStatus == "blocked" ? 1 : 0, helpers: nil, background: nil))
        }
        let chats: [ThreadRow] = held.sorted { $0.summary.updatedAt > $1.summary.updatedAt }
        // Its main chat (item 2608) as the agents say it; one deleted here meanwhile is none. A Mac from before Start
        // fresh names no main chat (issue 1861): its `home` is item 1233's newest chat, not a main one, and the bot opens
        // the chat that moved last, as it did before item 2608. Only a marked home is the main chat.
        let main: BotMain =
            if !read.contains(record.id) {
                .unread
            } else if answers[record.id] == .unmarked {
                .unread
            } else if let home = homes[record.id], !gone.contains(home.id) {
                .chat(home.id)
            } else {
                .none
            }
        return Bot(
            record: record, chats: chats, main: main, canStartFresh: startsFresh,
            unread: chats.filter { $0.summary.hasUnread && isConversation($0.summary) }.count, asks: chats.reduce(0) { $0 + $1.asks },
            load: loads[record.id])
    }
    let rank: [String: Int] = Dictionary(pinned.enumerated().map { ($1, $0) }, uniquingKeysWith: { first, _ in first })
    let agentBots: [Bot] = others.map(bot).sorted { left, right in
        switch (rank[left.id], rank[right.id]) {
        case (let l?, let r?): return l < r
        case (.some, nil): return true
        case (nil, .some): return false
        case (nil, nil): return left.movedAt > right.movedAt
        }
    }
    return [bot(dotRecord)] + agentBots
}

/// How many bots other than `current` have something unread, muted ones aside: the "‹ N" of a bot's chat and the
/// home's "N unread" pill (with `current` `nil`).
public func unreadBots(_ bots: [Bot], except current: String?, muted: Set<String>) -> Int {
    bots.filter { $0.id != current && !muted.contains($0.id) && ($0.unread > 0 || $0.asks > 0) }.count
}

/// A chat with something unread or waiting on the owner (item 2756), with the bot or group chat it stands under
/// (`owner`: a bot's id, or a team's for a group chat): a row of the home's list of unread chats, and what the unread
/// count beside a chat's back button counts.
public struct UnreadChat: Sendable, Hashable, Identifiable {
    public let owner: String
    public let row: ThreadRow

    public var id: String { row.summary.id }

    public init(owner: String, row: ThreadRow) {
        self.owner = owner
        self.row = row
    }
}

/// Whether a bot's chat asks for the owner (pure): an ask waits in it, whatever chat it is, or it is a conversation
/// (`isConversation`) holding something unread, its own or a task's (item 2756). What `Bot.unread` and `Bot.asks`
/// count, chat by chat.
public func botChatAttends(_ row: ThreadRow) -> Bool {
    row.asks > 0 || (isConversation(row.summary) && row.summary.hasUnread)
}

/// Whether a group chat's chat asks for the owner (pure): an ask waits in it, or it holds something unread.
public func groupChatAttends(_ row: ThreadRow) -> Bool {
    row.asks > 0 || row.summary.hasUnread
}

/// The chats with something unread or waiting on the owner (item 2756), muted bots and group chats aside, but the chat
/// `open` (the one on screen), the one that moved last first (pure): the unread count beside a chat's back button counts
/// them, and the home narrowed to the unread chats lists them, a row each. They are the same chats the bots' and the
/// group chats' marks count (`Bot.unread`, `Bot.asks`, `GroupChat.unread`, `GroupChat.asks`).
public func unreadChats(bots: [Bot], groups: [GroupChat], muted: Set<String>, except open: String?) -> [UnreadChat] {
    let ofBots: [UnreadChat] = bots.filter { !muted.contains($0.id) }.flatMap { bot in
        bot.chats.filter(botChatAttends).map { UnreadChat(owner: bot.id, row: $0) }
    }
    let ofGroups: [UnreadChat] = groups.filter { !muted.contains($0.id) }.flatMap { group in
        group.chats.filter(groupChatAttends).map { UnreadChat(owner: group.id, row: $0) }
    }
    return (ofBots + ofGroups)
        .filter { $0.id != open }
        .sorted { ($0.row.summary.updatedAt, $0.id) > ($1.row.summary.updatedAt, $1.id) }
}

/// What a tap on the unread count does (item 2756, the owner's report of 2026-12-07: one chat unread opened a list of
/// one face on an empty page): with exactly one unread chat, that chat opens; with several, the list of them.
public enum UnreadTap: Sendable, Hashable {
    case open(UnreadChat)
    case list
}

/// The doing of a tap on the unread count over `chats` (`unreadChats`), pure.
public func unreadTap(_ chats: [UnreadChat]) -> UnreadTap {
    chats.count == 1 ? .open(chats[0]) : .list
}

/// What the home's search finds (PLAN §27: bots, chats, messages, files): the bots whose name or role holds every word
/// and the group chats whose name does (item 2277, shown with the bots), the chats whose title or last line does, the
/// daemon's finds in what the chats say (a chat named once), and the files of the chats whose name holds the words.
public struct HomeFinds: Sendable, Equatable {
    public let bots: [Bot]
    public let groups: [GroupChat]
    public let chats: [ThreadRow]
    public let messages: [ChatHit]
    public let files: [FileHit]

    public init(bots: [Bot], groups: [GroupChat], chats: [ThreadRow], messages: [ChatHit], files: [FileHit]) {
        self.bots = bots
        self.groups = groups
        self.chats = chats
        self.messages = messages
        self.files = files
    }

    public var isEmpty: Bool { bots.isEmpty && groups.isEmpty && chats.isEmpty && messages.isEmpty && files.isEmpty }
}

public func homeFinds(_ query: String, bots: [Bot], groups: [GroupChat], hits: [ChatHit], files: [FileHit]) -> HomeFinds {
    let words: [String] = query.split(whereSeparator: \.isWhitespace).map(String.init)
    guard !words.isEmpty else { return HomeFinds(bots: [], groups: [], chats: [], messages: [], files: []) }
    func holds(_ texts: [String]) -> Bool {
        words.allSatisfy { word in texts.contains { $0.range(of: word, options: [.caseInsensitive, .diacriticInsensitive]) != nil } }
    }
    let foundBots: [Bot] = bots.filter { holds([$0.record.name, $0.record.role]) }
    let foundGroups: [GroupChat] = groups.filter { holds([$0.team.record.name, $0.team.record.role ?? ""]) }
    // The group chats' own chats are found by their titles as the bots' are (item 2277).
    let foundChats: [ThreadRow] = (bots.flatMap(\.chats) + groups.flatMap(\.chats)).filter { holds([$0.summary.title, $0.summary.lastMessage]) }
    let named: Set<String> = Set(foundChats.map(\.summary.id))
    var seen: Set<String> = named
    let messages: [ChatHit] = hits.filter { seen.insert($0.threadId).inserted }
    return HomeFinds(bots: foundBots, groups: foundGroups, chats: foundChats, messages: messages, files: files)
}

/// The chips over the search's finds (the owner's ask of 2026-11-27): everything, what the chats say (their titles and
/// their messages), the bots, or the files. A group chat found by its name stands with the bots.
public enum SearchScope: String, CaseIterable, Sendable {
    case all, messages, bots, files
}

/// How many finds of each kind All shows before its "See all" (the kind's chip).
public let searchAllShown: Int = 3

/// The finds a chip shows (pure): All a few of each kind, the others every find of their kind and nothing else.
public func scopedFinds(_ finds: HomeFinds, scope: SearchScope) -> HomeFinds {
    switch scope {
    case .all:
        HomeFinds(
            bots: Array(finds.bots.prefix(searchAllShown)), groups: Array(finds.groups.prefix(searchAllShown)),
            chats: Array(finds.chats.prefix(searchAllShown)),
            messages: Array(finds.messages.prefix(searchAllShown)), files: Array(finds.files.prefix(searchAllShown)))
    case .messages: HomeFinds(bots: [], groups: [], chats: finds.chats, messages: finds.messages, files: [])
    case .bots: HomeFinds(bots: finds.bots, groups: finds.groups, chats: [], messages: [], files: [])
    case .files: HomeFinds(bots: [], groups: [], chats: [], messages: [], files: finds.files)
    }
}

/// The scope whose chip shows every find of a kind All cut short ("See all"), for each of the kinds All shows (pure).
public func cutShort(_ finds: HomeFinds) -> Set<SearchScope> {
    var scopes: Set<SearchScope> = []
    if finds.bots.count > searchAllShown || finds.groups.count > searchAllShown { scopes.insert(.bots) }
    if finds.chats.count > searchAllShown || finds.messages.count > searchAllShown { scopes.insert(.messages) }
    if finds.files.count > searchAllShown { scopes.insert(.files) }
    return scopes
}

/// The word of a search snippet to find in its chat when the find opens it (the first the daemon marked `[...]`), so
/// that the chat opens at that message; `nil` for a snippet with no mark (pure).
public func markedWord(_ snippet: String) -> String? {
    guard let open = snippet.firstIndex(of: "["), let close = snippet[open...].firstIndex(of: "]") else { return nil }
    let word: String = String(snippet[snippet.index(after: open)..<close]).trimmingCharacters(in: .whitespaces)
    return word.isEmpty ? nil : word
}
