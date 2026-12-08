import Foundation

// Hide instead of delete (item 2465): a chat or a bot the owner hid leaves its list for the one "Hidden (N)" row at the
// list's foot, which opens them with Unhide. Hiding is a flag the lists read and nothing else: a hidden chat or bot that
// waits on the owner (an ask, a payment's above all) stays in sight, and every badge and count still counts it. The
// flag is the Mac's (`hidden_at`), the same on every device; a hide on its way in the outbox shows at once.

/// The chats whose hide or unhide is on its way in the outbox, and to which (pure): the newest of each wins; one the
/// daemon refused is not.
public func hidesUnderWay(_ outbox: [OutboxItem]) -> [String: Bool] {
    var hides: [String: Bool] = [:]
    for item in outbox where item.phase != .failed {
        if case .hide(let thread, let hidden) = item.action { hides[thread] = hidden }
    }
    return hides
}

/// Whether the owner hid the chat, on the Mac or on its way there (`pending`, `hidesUnderWay`). Pure.
public func isHidden(_ chat: ThreadSummary, pending: [String: Bool]) -> Bool {
    pending[chat.id] ?? (chat.hiddenAt != nil)
}

/// Whether a chat stands under Hidden rather than in its list: the owner hid it and nothing of it waits on them (no ask
/// and its run not blocked on one). Pure.
public func standsHidden(_ row: ThreadRow, pending: [String: Bool]) -> Bool {
    isHidden(row.summary, pending: pending) && row.asks == 0 && row.summary.latestStatus != "blocked"
}

/// Whether a bot's row stands under Hidden: the owner hid it and none of its chats waits on them. Dot is never hidden.
/// Pure.
public func standsHidden(_ bot: Bot) -> Bool {
    !bot.isDot && bot.record.hiddenAt != nil && bot.asks == 0
}

/// Whether a group chat's row stands under Hidden (item 2882): the owner hid its team (`TeamRecord.hidden_at`) and none of
/// its chats waits on them. The flag is the team's own, as a bot's is the bot's. Pure.
public func standsHidden(_ group: GroupChat) -> Bool {
    group.team.record.hiddenAt != nil && group.asks == 0
}
