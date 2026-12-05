import XCTest

@testable import DotEngine

/// Where a chat was being read (item 2577): the message at the top of the view and the offset from it, kept on the phone.
final class ReadPlaceTests: XCTestCase {
    private var messages: [PlacedMessage] {
        [
            PlacedMessage(id: "u:run_a", top: 0, bottom: 40),
            PlacedMessage(id: "r:run_a", top: 48, bottom: 200),
            PlacedMessage(id: "u:run_b", top: 220, bottom: 260),
        ]
    }

    func testTheMessageThatOwnsTheTopOfTheViewIsKeptWithTheOffset() {
        XCTAssertEqual(placeAtTop(messages, viewTop: 10), ReadPlace(messageId: "u:run_a", offset: 10))
        XCTAssertEqual(placeAtTop(messages, viewTop: 100), ReadPlace(messageId: "r:run_a", offset: 52))
        XCTAssertEqual(placeAtTop(messages, viewTop: 40), ReadPlace(messageId: "r:run_a", offset: -8), "a gap: the next message, a little below the top")
        XCTAssertNil(placeAtTop([], viewTop: 0))
        XCTAssertNil(placeAtTop(messages, viewTop: 400), "every message is above the view")
        XCTAssertEqual(scrollTop(messageTop: 500, offset: 20), 520)
        XCTAssertEqual(scrollTop(messageTop: 500, offset: -8), 492)
    }

    func testALoadedMessageIsRestoredAnOlderOneIsLoadedAndAGoneOneOpensAtTheNewest() {
        let place = ReadPlace(messageId: "u:run_a", offset: 12)
        XCTAssertEqual(openingPlace(place, loadedRuns: ["run_b"], loadedMessages: ["u:run_a"], more: false), .restore(place))
        // Newer messages arrived. The old one is still loaded, so the chat opens there, not on the newest.
        XCTAssertEqual(
            openingPlace(place, loadedRuns: ["run_a", "run_b", "run_c"], loadedMessages: ["u:run_a", "r:run_c"], more: false), .restore(place))
        XCTAssertEqual(openingPlace(place, loadedRuns: ["run_c"], loadedMessages: [], more: true), .load(place))
        XCTAssertEqual(openingPlace(place, loadedRuns: ["run_c"], loadedMessages: [], more: false), .newest)
        XCTAssertEqual(openingPlace(nil, loadedRuns: ["run_a"], loadedMessages: [], more: true), .newest)
        XCTAssertEqual(openingPlace(ReadPlace(messageId: "s:12", offset: 4), loadedRuns: ["run_a"], loadedMessages: [], more: true), .newest)
        XCTAssertEqual(runOfMessage("u:run_a"), "run_a")
        XCTAssertEqual(runOfMessage("r:run_a"), "run_a")
        XCTAssertNil(runOfMessage("s:12"))
        XCTAssertNil(runOfMessage("u:"))
        XCTAssertTrue(isReadAnchor("u:run_a"))
        XCTAssertFalse(isReadAnchor("steps:t:1"))
    }

    func testOnlyADrawnMessageIsRestored() {
        // The run is loaded and its answer is not drawn: a scroll to it would move nothing and leave the chat at its top.
        let answer = ReadPlace(messageId: "r:run_x", offset: 30)
        XCTAssertEqual(openingPlace(answer, loadedRuns: ["run_x", "run_y"], loadedMessages: ["u:run_x", "u:run_y"], more: true), .newest)
        XCTAssertEqual(openingPlace(answer, loadedRuns: ["run_x"], loadedMessages: ["u:run_x"], more: false), .newest)
        // A run with no message of the owner's (a routine or a share): its answer is drawn, the saved owner's message is not.
        let owners = ReadPlace(messageId: "u:run_r", offset: 0)
        XCTAssertEqual(openingPlace(owners, loadedRuns: ["run_r"], loadedMessages: ["r:run_r"], more: true), .newest)
        // The message itself is drawn.
        XCTAssertEqual(openingPlace(answer, loadedRuns: ["run_x"], loadedMessages: ["u:run_x", "r:run_x"], more: true), .restore(answer))
    }

    func testThePlaceIsKeptPerChatAndABrokenStoreReadsAsNone() throws {
        let suite = "read-place-\(UUID().uuidString)"
        let defaults = try XCTUnwrap(UserDefaults(suiteName: suite))
        defaults.removePersistentDomain(forName: suite)
        ReadPlaceStore.write(ReadPlace(messageId: "u:run_a", offset: 12), "thr_a", defaults)
        ReadPlaceStore.write(ReadPlace(messageId: "r:run_b", offset: 0), "thr_b", defaults)
        XCTAssertEqual(ReadPlaceStore.read("thr_a", defaults), ReadPlace(messageId: "u:run_a", offset: 12))
        XCTAssertEqual(ReadPlaceStore.read("thr_b", defaults), ReadPlace(messageId: "r:run_b", offset: 0))
        ReadPlaceStore.forget("thr_a", defaults)
        XCTAssertNil(ReadPlaceStore.read("thr_a", defaults))
        XCTAssertEqual(ReadPlaceStore.read("thr_b", defaults), ReadPlace(messageId: "r:run_b", offset: 0))
        defaults.set("{", forKey: ReadPlaceStore.key)
        XCTAssertNil(ReadPlaceStore.read("thr_b", defaults), "a store that cannot be read is no place")
        XCTAssertEqual(openingPlace(ReadPlace(messageId: "", offset: 1), loadedRuns: [], loadedMessages: [], more: true), .newest)
        XCTAssertEqual(
            openingPlace(ReadPlace(messageId: "u:run_a", offset: .nan), loadedRuns: ["run_a"], loadedMessages: ["u:run_a"], more: false), .newest)
    }

    func testTheStepIntoAMessageStaysInsideItAsItIsDrawnNow() {
        XCTAssertEqual(stepInto(ReadPlace(messageId: "r:run_a", offset: 0), height: 400), 0)
        XCTAssertEqual(stepInto(ReadPlace(messageId: "r:run_a", offset: 357), height: 400), 357)
        XCTAssertEqual(stepInto(ReadPlace(messageId: "r:run_a", offset: 357), height: 120), 119, "a message drawn shorter keeps its last point at the top")
        XCTAssertEqual(stepInto(ReadPlace(messageId: "u:run_a", offset: -14), height: 60), -14, "a message a little below the top stays there")
    }
}
