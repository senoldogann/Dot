import XCTest

@testable import DotNext

/// Item 2848: one copy of a video or a sound at a time for Save to Files, and closing the sheet cancels the one at work.
@MainActor
final class MediaSaveSlotTests: XCTestCase {
    func testASecondAskWhileOneIsAtWorkDoesNothing() async {
        let slot: MediaSaveSlot = MediaSaveSlot()
        var runs: Int = 0
        let (gate, release) = AsyncStream<Void>.makeStream()
        let first: Bool = slot.start {
            runs += 1
            for await _ in gate { break }
        }
        XCTAssertTrue(first)
        XCTAssertTrue(slot.isBusy)
        let second: Bool = slot.start { runs += 100 }
        XCTAssertFalse(second, "a copy is already being made")
        release.yield()
        while slot.isBusy { await Task.yield() }
        XCTAssertEqual(runs, 1)
        let third: Bool = slot.start { runs += 1 }
        XCTAssertTrue(third, "the next copy may start once the first is done")
        while slot.isBusy { await Task.yield() }
        XCTAssertEqual(runs, 2)
    }

    func testCancellingCancelsTheCopyAtWorkAndFreesTheSlot() async {
        let slot: MediaSaveSlot = MediaSaveSlot()
        var sawCancel: Bool = false
        var started: Bool = false
        _ = slot.start {
            started = true
            while !Task.isCancelled { await Task.yield() }
            sawCancel = true
        }
        while !started { await Task.yield() }
        slot.cancel()
        XCTAssertFalse(slot.isBusy)
        let again: Bool = slot.start {}
        XCTAssertTrue(again, "a copy may start after the sheet's was closed")
        while !sawCancel { await Task.yield() }
        XCTAssertTrue(sawCancel)
        while slot.isBusy { await Task.yield() }
    }
}
