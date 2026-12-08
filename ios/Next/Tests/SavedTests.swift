import DotEngine
import XCTest

@testable import DotNext

/// The Saved list (item 2870): the line under a page, the search text and the wire shape.
final class SavedTests: XCTestCase {
    private let english: Locale = Locale(identifier: "en_US")
    private let page: String = "page_" + String(repeating: "a", count: 24)

    func testTheListLineSaysTheRevisionAndWhenItChanged() {
        let output: SavedOutput = SavedOutput(
            id: "saved_1", threadId: "thr_1", title: "Plan", pinnedAt: nil, createdAt: 1_800_000_000, updatedAt: 1_800_000_000,
            revision: 4, pageId: page)
        XCTAssertTrue(savedMeta(output, locale: english).contains("4"))
        XCTAssertEqual(savedQuery("  plan \n"), "plan", "a search is read without the spaces round it")
    }

    func testTheWireShapeDecodes() throws {
        let json: String = """
            {"id":"saved_1","thread_id":"thr_1","title":"Plan","kind":"page","pinned_at":1800000200.5,"created_at":1800000000,"updated_at":1800000100,"revision":2,"page_id":"\(page)"}
            """
        let decoded: SavedOutput = try JSONDecoder().decode(SavedOutput.self, from: Data(json.utf8))
        XCTAssertEqual(decoded.threadId, "thr_1")
        XCTAssertTrue(decoded.pinned)
        XCTAssertEqual(decoded.revision, 2)
    }
}
