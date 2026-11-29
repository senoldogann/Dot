import XCTest

@testable import DotEngine

final class UploadSharesTests: XCTestCase {
    /// Item 2109: the bubble's files show their share sent; none once the Mac has them, none while the link is down.
    func testUploadSharesOfAMessagesFiles() {
        var item: OutboxItem = OutboxItem(
            id: "k", action: .message(thread: "thr_1", text: "t", images: ["a", "b", "c"], uploaded: ["att_1"], picks: .none), createdAt: 0)
        XCTAssertEqual(uploadShares(of: item, count: 3, online: true), [nil, 0, 0], "the first is kept, the others wait")
        item.phase = .sending
        item.attachmentUpload = AttachmentUploadProgress(number: 2, count: 3, percent: 40)
        XCTAssertEqual(uploadShares(of: item, count: 3, online: false), [nil, 0.4, 0], "a sending item rings even as the link falters")
        item.phase = .waiting
        XCTAssertEqual(uploadShares(of: item, count: 3, online: false), [nil, nil, nil], "waiting for the link: no ring")
        item.phase = .failed
        XCTAssertEqual(uploadShares(of: item, count: 3, online: true), [nil, nil, nil], "refused: the line under it says why")
        XCTAssertEqual(uploadShares(of: nil, count: 2, online: true), [nil, nil], "the Mac took the message")
    }
}
