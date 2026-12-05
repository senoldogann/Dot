import Foundation
import os

// Where a chat was being read (item 2577), the same rule as the web's `readplace.js`: the message at the top of the
// visible area, and how far the view sits below that message's top. One place per chat, on this phone.

/// A message's edges in one coordinate space, for deciding which one owns the top of the view.
public struct PlacedMessage: Equatable, Sendable {
    public var id: String
    public var top: Double
    public var bottom: Double

    public init(id: String, top: Double, bottom: Double) {
        self.id = id
        self.top = top
        self.bottom = bottom
    }
}

/// The message a chat was left on, and how far the view's top sat below that message's top.
public struct ReadPlace: Equatable, Sendable, Codable {
    public var messageId: String
    public var offset: Double

    public init(messageId: String, offset: Double) {
        self.messageId = messageId
        self.offset = offset
    }
}

/// How far into its message the view steps once that message stands at the top: the kept offset, held inside the message
/// as it is drawn now (a message drawn shorter than when it was left, at another width or text size, keeps its last point
/// at the top). The transcript scrolls to the message's own id and then by this many points (item 2639): a mark nested in
/// the message's row, scrolled to as an id, did not bring the view into the message on iOS 27.2.
public func stepInto(_ place: ReadPlace, height: Double) -> Double {
    min(place.offset, max(0, height - 1))
}

/// What opening a chat does with a saved place.
public enum Opening: Equatable, Sendable {
    case newest
    case restore(ReadPlace)
    case load(ReadPlace)
}

/// Whether `id` is a message the reading place can name: the owner's (`u:`) or the answer (`r:`). A step's id changes
/// as the run grows, so it is never the place.
public func isReadAnchor(_ id: String) -> Bool {
    (id.hasPrefix("u:") && id.count > 2) || (id.hasPrefix("r:") && id.count > 2)
}

/// The run a message id names, or nil when the id names no run.
public func runOfMessage(_ id: String) -> String? {
    guard isReadAnchor(id) else { return nil }
    return String(id.dropFirst(2))
}

/// The message that owns the top edge of the view. `messages` are top to bottom. The offset is how far the view's top
/// sits below the message's top (negative when the message starts a little below the top). Nil when every message is
/// above the view, or there are none.
public func placeAtTop(_ messages: [PlacedMessage], viewTop: Double) -> ReadPlace? {
    for message in messages where message.bottom > viewTop {
        return ReadPlace(messageId: message.id, offset: (viewTop - message.top).rounded())
    }
    return nil
}

/// The scroll offset that puts a message whose top is `messageTop` in the content at `offset` below the view's top.
public func scrollTop(messageTop: Double, offset: Double) -> Double {
    messageTop + offset
}

/// What opening a chat does with `place`. A message that is drawn is restored, even when newer ones arrived after it:
/// only a drawn id can be scrolled to, and a scroll to one that is not moves nothing and leaves the chat at its top
/// (item 2132). One whose run is not loaded yet, and older runs remain, is loaded the way earlier activity is. One
/// whose run is loaded but which is not drawn (an answer the run no longer shows, or a run with no message of the
/// owner's) is gone, as is one with no older runs left: those open at the newest message.
public func openingPlace(_ place: ReadPlace?, loadedRuns: [String], loadedMessages: [String], more: Bool) -> Opening {
    guard let place, !place.messageId.isEmpty, place.offset.isFinite else { return .newest }
    if loadedMessages.contains(place.messageId) { return .restore(place) }
    guard let run = runOfMessage(place.messageId), !loadedRuns.contains(run) else { return .newest }
    return more ? .load(place) : .newest
}

/// The places this phone holds, under `dot.readPlace`, one per chat. A store that cannot be read or written is logged
/// and reads as no place, so the chat opens at its newest message.
public enum ReadPlaceStore {
    public static let key: String = "dot.readPlace"
    private static let logger: Logger = Logger(subsystem: "dev.dotagent.phone.next", category: "read-place")

    public static func read(_ thread: String, _ defaults: UserDefaults) -> ReadPlace? {
        guard let map = decoded(defaults), let place = map[thread], !place.messageId.isEmpty, place.offset.isFinite else { return nil }
        return place
    }

    public static func write(_ place: ReadPlace, _ thread: String, _ defaults: UserDefaults) {
        var map = decoded(defaults) ?? [:]
        map[thread] = place
        store(map, thread, defaults)
    }

    public static func forget(_ thread: String, _ defaults: UserDefaults) {
        guard var map = decoded(defaults), map[thread] != nil else { return }
        map[thread] = nil
        if map.isEmpty {
            defaults.removeObject(forKey: key)
        } else {
            store(map, thread, defaults)
        }
    }

    private static func store(_ map: [String: ReadPlace], _ thread: String, _ defaults: UserDefaults) {
        do {
            defaults.set(try JSONEncoder().encode(map), forKey: key)
        } catch {
            logger.error(
                "read place not saved thread=\(thread, privacy: .public) chats=\(map.count, privacy: .public) error=\(String(describing: error), privacy: .public)")
        }
    }

    private static func decoded(_ defaults: UserDefaults) -> [String: ReadPlace]? {
        let data = defaults.data(forKey: key) ?? defaults.string(forKey: key)?.data(using: .utf8)
        guard let data else { return [:] }
        do {
            return try JSONDecoder().decode([String: ReadPlace].self, from: data)
        } catch {
            logger.error(
                "read places unreadable key=\(key, privacy: .public) bytes=\(data.count, privacy: .public) error=\(String(describing: error), privacy: .public)")
            return nil
        }
    }
}
