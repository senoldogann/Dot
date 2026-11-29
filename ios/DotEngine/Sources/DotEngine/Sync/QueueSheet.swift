import Foundation

/// The queued messages the queue sheet shows (item 2134): those the Mac lists, but one this phone took out (`leaving`)
/// while the Mac still lists it, unless the outbox holds its removal failed with no newer removal of it on its way (the
/// Mac refused it): that message shows again. Pure.
public func shownQueue(_ messages: [QueuedMessageView], leaving: Set<String>, outbox: [OutboxItem]) -> [QueuedMessageView] {
    var refused: Set<String> = []
    for item in outbox {
        guard case .removeQueued(_, let id) = item.action else { continue }
        if item.phase == .failed { refused.insert(id) } else { refused.remove(id) }
    }
    return messages.filter { !leaving.contains($0.id) || refused.contains($0.id) }
}
