import Foundation

// The chat switcher (item 2241): a strip under a chat's header with the other chats the owner may want while this one is
// on screen, so that a bot with several chats at work, or a chat whose helpers (a team's bots) work side by side, is
// gone through with one tap each instead of back, the profile, and in again.

/// How a chat of the switcher stands, as its chip marks it.
public enum SwitchMark: Sendable, Hashable {
    case needsYou
    case working
    case failed
    case done
}

/// One chip of the switcher: a chat to go to, its title, the bot whose face it shows (`nil`: the mark alone) and how it
/// stands.
public struct SwitchChat: Sendable, Hashable, Identifiable {
    public let id: String
    public let title: String
    public let agentId: String?
    public let mark: SwitchMark

    public init(id: String, title: String, agentId: String?, mark: SwitchMark) {
        self.id = id
        self.title = title
        self.agentId = agentId
        self.mark = mark
    }
}

/// How a chat's row stands as a chip marks it (pure): what waits on the owner, what works, else how its newest run ended.
public func switchMark(_ row: ThreadRow) -> SwitchMark {
    switch rowState(row) {
    case .needsYou: .needsYou
    case .working, .waitingOnHelpers: .working
    // A run that ended partly done (item 2581) delivered its answer, so it is no failure here.
    case .waiting, .rest:
        row.summary.latestStatus == "failed" && !endedPartial(status: "failed", endReason: row.summary.latestEndReason)
            ? .failed : .done
    }
}

/// How a helper stands as a chip marks it (pure).
public func switchMark(_ helper: HelperView) -> SwitchMark {
    switch helperPhase(helper.status) {
    case .working, .stopping: .working
    case .waitingOnYou: .needsYou
    case .failed: .failed
    case .stopped, .done: .done
    }
}

/// The bot's chats its switcher offers while its screen shows `open` (pure): each that waits on the owner or works, and
/// the open one, the newest started first, so that a chip keeps its place while the chats move; none when that leaves
/// fewer than two, where there is nowhere to go.
public func botSwitchChats(_ rows: [ThreadRow], open: String) -> [SwitchChat] {
    let shown: [ThreadRow] = rows.filter { row in
        let mark: SwitchMark = switchMark(row)
        return row.summary.id == open || mark == .needsYou || mark == .working
    }
    guard shown.count >= 2 else { return [] }
    return shown
        .sorted { ($0.summary.createdAt, $0.summary.id) > ($1.summary.createdAt, $1.summary.id) }
        .map { SwitchChat(id: $0.summary.id, title: $0.summary.title, agentId: nil, mark: switchMark($0)) }
}

/// The helpers' chats of a chat's newest run (`run`) its switcher offers (pure): each helper's chat once, those that
/// ended too (their results are read there), in the order the helpers started, by its short title, marked as its newest
/// helper there stands; none when there are fewer than two (one helper is its row of the stream).
public func helperSwitchChats(_ helpers: [HelperView], run: String?) -> [SwitchChat] {
    guard let run else { return [] }
    var order: [String] = []
    var newest: [String: HelperView] = [:]
    for helper in helpers.filter({ $0.parentRunId == run }).sorted(by: { ($0.startedAt, $0.runId) < ($1.startedAt, $1.runId) }) {
        if newest[helper.threadId] == nil { order.append(helper.threadId) }
        newest[helper.threadId] = helper
    }
    guard order.count >= 2 else { return [] }
    return order.compactMap { thread in
        newest[thread].map { SwitchChat(id: thread, title: $0.shortTitle, agentId: $0.agentId, mark: switchMark($0)) }
    }
}
