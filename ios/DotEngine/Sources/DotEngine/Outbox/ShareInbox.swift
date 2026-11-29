import Foundation
import os

/// Where a message the share sheet's Dot made goes: a new chat with Dot or with one of the owner's agents, or a chat
/// that is there.
public enum ShareTarget: Codable, Sendable, Hashable {
    /// A new chat; `agent` is one of the owner's agents, `nil` for Dot.
    case newChat(agent: String?)
    case chat(thread: String)
}

/// A file the share sheet kept beside its message, in the share inbox's folder.
public struct SharedFile: Codable, Sendable, Equatable {
    public let name: String
    public let mediaType: String
    /// The file's name in the inbox's folder.
    public let stored: String
    public let byteCount: Int
}

/// A message the share sheet's Dot made (item 2143): what the owner shared from another app, with their words, for one
/// chat. `id` is the message's key, so that the daemon starts it once however often it is sent.
public struct SharedSend: Codable, Sendable, Equatable, Identifiable {
    public let id: String
    public let target: ShareTarget
    public let text: String
    public let createdAt: Double
    public let files: [SharedFile]
}

/// The share sheet's messages that the app has not yet taken into its outbox (item 2143): one JSON file each, with its
/// files beside it, under the engine's `v2/share-inbox/` folder of DotNext's app group.
///
/// The share sheet is a process of its own, and the outbox's file is the app's alone (its actor holds the items in
/// memory and writes them whole), so the sheet never writes the outbox: it keeps its message here first, then sends it
/// at once over the phone's key. Sent, or refused, the message leaves this folder; not sent (the Mac out of reach, the
/// sheet ended by the system), it stays, and the app takes it into its outbox when it opens or comes back to the front,
/// where it waits for the link as any message typed in the app. Both go with the message's key, so a message sent by
/// the sheet and taken again by the app is still the daemon's one message.
public struct ShareInbox: Sendable {
    public let folder: URL
    private static let logger: Logger = Logger(subsystem: "dev.dotagent.phone.next", category: "share")

    public init(folder: URL) {
        self.folder = folder
    }

    /// The inbox of DotNext's app group; `nil` when the group is not there (a build without the entitlement).
    public static func inGroup() -> ShareInbox? {
        Engine.groupFolder().map { ShareInbox(folder: $0.appending(path: "share-inbox", directoryHint: .isDirectory)) }
    }

    private func record(_ id: String) -> URL { folder.appending(path: "\(id).json") }

    /// Keeps a message for `target`: its files first, then its record, so that a record never names a file the disk
    /// does not hold. `files` are each a name, a media type and the bytes.
    public func keep(id: String, target: ShareTarget, text: String, files: [(name: String, mediaType: String, data: Data)], now: Double) throws -> SharedSend {
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        var kept: [SharedFile] = []
        do {
            for (number, file) in files.enumerated() {
                let stored: String = "\(id)-\(number).file"
                try file.data.write(to: folder.appending(path: stored), options: [.atomic])
                kept.append(SharedFile(name: file.name, mediaType: file.mediaType, stored: stored, byteCount: file.data.count))
            }
            let send: SharedSend = SharedSend(id: id, target: target, text: text, createdAt: now, files: kept)
            try JSONEncoder().encode(send).write(to: record(id), options: [.atomic])
            return send
        } catch {
            for file in kept { try? FileManager.default.removeItem(at: folder.appending(path: file.stored)) }
            throw error
        }
    }

    /// The messages kept, the oldest first. A record that cannot be read is moved aside (`.unreadable`) and logged, not
    /// dropped and not read again.
    public func pending() -> [SharedSend] {
        guard let names: [URL] = try? FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: nil) else { return [] }
        var found: [SharedSend] = []
        for file in names where file.pathExtension == "json" {
            do {
                let send: SharedSend = try JSONDecoder().decode(SharedSend.self, from: Data(contentsOf: file))
                // A record names only files `keep` wrote, `<id>-<n>.file` in this folder; any other name is not read.
                for (number, kept) in send.files.enumerated() where kept.stored != "\(send.id)-\(number).file" {
                    throw CocoaError(.fileReadInvalidFileName, userInfo: [NSFilePathErrorKey: kept.stored])
                }
                found.append(send)
            } catch {
                Self.logger.error("a shared message could not be read: file=\(file.lastPathComponent, privacy: .public) error=\(String(describing: error), privacy: .public)")
                try? FileManager.default.moveItem(at: file, to: file.appendingPathExtension("unreadable"))
            }
        }
        return found.sorted { $0.createdAt < $1.createdAt }
    }

    /// Lets a message go: its record first (a file left behind is never sent), then its files.
    public func remove(_ send: SharedSend) {
        try? FileManager.default.removeItem(at: record(send.id))
        for file in send.files { try? FileManager.default.removeItem(at: folder.appending(path: file.stored)) }
    }

    /// A file of a message as the outbox and the API take it: a file of the app's own, uploaded as it is.
    public func attachment(_ file: SharedFile) -> OutgoingAttachment {
        OutgoingAttachment(name: file.name, mediaType: file.mediaType, file: folder.appending(path: file.stored), byteCount: file.byteCount)
    }
}

/// The outbox's doing for a shared message (pure): a new chat started with the daemon's choices, or a message for a
/// chat, queued behind its run as any message the owner types.
public func outboxAction(of send: SharedSend) -> OutboxItem.Action {
    switch send.target {
    case .newChat(let agent): .newChat(text: send.text, images: [], uploaded: [], start: .daemons, agent: agent)
    case .chat(let thread): .message(thread: thread, text: send.text, images: [], uploaded: [], picks: .none)
    }
}

/// Sends a shared message at once, as the outbox would: its files uploaded, then the chat started or the message
/// queued, under the message's key. Thrown failures are the caller's to tell apart (``DaemonRequestError/isRetryable``).
public func deliver(_ send: SharedSend, inbox: ShareInbox, api: DaemonAPI) async throws(DaemonRequestError) {
    var ids: [String] = []
    for file in send.files {
        ids.append(try await api.uploadAttachment(inbox.attachment(file), folder: inbox.folder) { _ in })
    }
    switch send.target {
    case .newChat(let agent):
        _ = try await api.startChat(NewChatMessage(goal: send.text, key: send.id, attachments: ids, start: .daemons, agentId: agent))
    case .chat(let thread):
        _ = try await api.queue(QueueMessage(text: send.text, key: send.id, attachments: ids, skills: [], accounts: [], planFirst: false, once: nil), thread: thread)
    }
}

/// The words of a shared message (pure): what the owner wrote, then the texts and the addresses shared, each on its own
/// line; "Look at this." when the owner wrote nothing. A text that only repeats an address shared (X and LinkedIn share
/// a post's address as its text too) is said once.
public func sharedWords(note: String, texts: [String], urls: [URL]) -> String {
    let asked: String = note.trimmingCharacters(in: .whitespacesAndNewlines)
    let addresses: [String] = urls.map(\.absoluteString)
    let said: [String] = texts.map { $0.trimmingCharacters(in: .whitespacesAndNewlines) }.filter { !$0.isEmpty && !addresses.contains($0) }
    return ([asked.isEmpty ? "Look at this." : asked] + said + addresses).joined(separator: "\n\n")
}

extension Outbox {
    /// Takes the share sheet's messages into the outbox (item 2143), each under its own key, its files copied in; a
    /// message taken leaves the inbox. One that cannot be kept stays there for the next time, and is logged.
    public func adopt(from inbox: ShareInbox) -> Int {
        var taken: Int = 0
        for send in inbox.pending() {
            do {
                // Taken already (the app ended before the inbox let it go): the outbox's own item stands.
                if !current.contains(where: { $0.id == send.id }) {
                    try enqueue(outboxAction(of: send), id: send.id, attachments: send.files.map(inbox.attachment))
                }
                inbox.remove(send)
                taken += 1
            } catch {
                Logger(subsystem: "dev.dotagent.phone.next", category: "share").error(
                    "a shared message could not be taken into the outbox: id=\(send.id, privacy: .public) error=\(String(describing: error), privacy: .public)")
            }
        }
        return taken
    }
}
