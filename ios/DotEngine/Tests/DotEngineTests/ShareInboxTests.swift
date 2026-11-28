import Foundation
import XCTest

@testable import DotEngine

/// The share sheet's inbox (item 2143): a shared message is kept before it is sent, sent once under its key, and taken
/// into the app's outbox when the sheet could not send it.
final class ShareInboxTests: XCTestCase {
    private var folder: URL!
    private var daemon: FakeDaemon!

    override func setUp() async throws {
        folder = scratchFolder()
        daemon = FakeDaemon(version: "1.0")
        daemon.addChat("thr_1", title: "Chat")
    }

    override func tearDown() async throws { try? FileManager.default.removeItem(at: folder) }

    private var inbox: ShareInbox { ShareInbox(folder: folder.appending(path: "share-inbox", directoryHint: .isDirectory)) }

    func testTheWordsSayTheNoteThenWhatWasSharedAndAnAddressOnce() throws {
        let post: URL = try XCTUnwrap(URL(string: "https://x.com/someone/status/1"))
        XCTAssertEqual(
            sharedWords(note: "  Install this skill ", texts: ["https://x.com/someone/status/1", " A post "], urls: [post]),
            "Install this skill\n\nA post\n\nhttps://x.com/someone/status/1")
        XCTAssertEqual(sharedWords(note: "", texts: [], urls: [post]), "Look at this.\n\nhttps://x.com/someone/status/1")
    }

    func testAKeptMessageIsReadBackWithItsFilesAndLeavesWhole() throws {
        let kept: SharedSend = try inbox.keep(
            id: "key-0000000000000001", target: .newChat(agent: "agt_1"), text: "Look",
            files: [(name: "shared-1.jpg", mediaType: "image/jpeg", data: Data([1, 2, 3]))], now: 10)
        XCTAssertEqual(inbox.pending(), [kept])
        XCTAssertEqual(kept.files.first?.byteCount, 3)
        XCTAssertEqual(outboxAction(of: kept), .newChat(text: "Look", images: [], uploaded: [], start: .daemons, agent: "agt_1"))
        inbox.remove(kept)
        XCTAssertEqual(inbox.pending(), [])
        let left: [String] = (try? FileManager.default.contentsOfDirectory(atPath: inbox.folder.path)) ?? []
        XCTAssertEqual(left, [], "no file of a message let go stays behind")
    }

    func testAMessageForAChatIsQueuedThereUnderItsKeyWithItsFileUploadedFirst() async throws {
        let kept: SharedSend = try inbox.keep(
            id: "key-0000000000000002", target: .chat(thread: "thr_1"), text: "Explain the takeaway",
            files: [(name: "shared-1.jpg", mediaType: "image/jpeg", data: Data([9]))], now: 10)
        try await deliver(kept, inbox: inbox, api: daemon.api())
        XCTAssertEqual(daemon.count("PUT", "/api/attachments/stream"), 1)
        let body: Data = try XCTUnwrap(daemon.bodies("POST", "/threads/thr_1/queue").last)
        let sent: QueueMessage = try JSONDecoder().decode(QueueMessage.self, from: body)
        XCTAssertEqual(sent.key, "key-0000000000000002")
        XCTAssertEqual(sent.text, "Explain the takeaway")
        XCTAssertEqual(sent.attachments, ["att_1"])
    }

    func testTheAppTakesWhatTheSheetCouldNotSendIntoItsOutboxOnceUnderTheSameKey() async throws {
        let kept: SharedSend = try inbox.keep(
            id: "key-0000000000000003", target: .newChat(agent: nil), text: "Review this article",
            files: [(name: "shared-1.jpg", mediaType: "image/jpeg", data: Data([7, 7]))], now: 10)
        let outbox: Outbox = Outbox(
            directory: folder.appending(path: "outbox", directoryHint: .isDirectory), api: daemon.api(), link: LinkWatcher(initial: .down),
            clock: ManualClock(at: 1_800_000_000), policy: .delivery, jitter: { 0 }, maySend: { _ in true })
        let taken: Int = await outbox.adopt(from: inbox)
        XCTAssertEqual(taken, 1)
        XCTAssertEqual(inbox.pending(), [], "a message taken leaves the inbox")
        let items: [OutboxItem] = await outbox.current
        XCTAssertEqual(items.map(\.id), [kept.id], "the sheet's key is the outbox's: the daemon starts it once")
        XCTAssertEqual(items.first?.kind, .run)
        XCTAssertEqual(items.first?.images.count, 1, "its file came with it")
        // The same message kept again (the app ended before the inbox let it go) is not a second item.
        _ = try inbox.keep(id: kept.id, target: kept.target, text: kept.text, files: [], now: 11)
        _ = await outbox.adopt(from: inbox)
        let again: [OutboxItem] = await outbox.current
        XCTAssertEqual(again.map(\.id), [kept.id])
        XCTAssertEqual(inbox.pending(), [])
        await outbox.suspend()
    }

    func testARecordThatCannotBeReadIsSetAsideNotReadAgain() throws {
        try FileManager.default.createDirectory(at: inbox.folder, withIntermediateDirectories: true)
        try Data("not json".utf8).write(to: inbox.folder.appending(path: "broken.json"))
        XCTAssertEqual(inbox.pending(), [])
        XCTAssertTrue(FileManager.default.fileExists(atPath: inbox.folder.appending(path: "broken.json.unreadable").path))
        XCTAssertEqual(inbox.pending(), [])
    }
}
