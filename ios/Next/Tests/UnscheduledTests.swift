import DotEngine
import XCTest

@testable import DotNext

/// The row of an unscheduled thing (item 2851): the daemon's words read as the web's section says them, and the wire
/// shape decodes.
final class UnscheduledTests: XCTestCase {
    private func item(kind: String = "todo", status: String = "open", writtenBy: String = "owner") -> UnscheduledItem {
        UnscheduledItem(id: "t1", kind: kind, title: "Book the dentist", why: "It helps.", status: status, writtenBy: writtenBy, updatedAt: 1_800_000_000)
    }

    func testTheWireShapeDecodes() throws {
        let json: String = """
            {"id":"o1","kind":"objective","title":"Learn Finnish","why":"Weekly lessons.","status":"active","written_by":"dot","updated_at":1799999000.5}
            """
        let decoded: UnscheduledItem = try JSONDecoder().decode(UnscheduledItem.self, from: Data(json.utf8))
        XCTAssertEqual(decoded.id, "o1")
        XCTAssertEqual(decoded.writtenBy, "dot")
        XCTAssertEqual(decoded.updatedAt, 1_799_999_000.5)
    }

    func testARowSaysWhichListWhoWroteItAndWhereItStands() {
        let app: Bundle = Bundle(for: AppBundleAnchor.self)
        func word(_ key: String.LocalizationValue) -> String { String(localized: key, bundle: app) }
        XCTAssertEqual(
            unscheduledLine(item(status: "doing")),
            [word("Dot's list"), word("You wrote it"), word("Doing now")].joined(separator: " · "))
        XCTAssertEqual(
            unscheduledLine(item(kind: "objective", status: "active", writtenBy: "dot")),
            [word("Objective"), word("Dot wrote it"), word("Active")].joined(separator: " · "))
    }

    func testEveryKindStatusAndWriterHasItsOwnWords() {
        let kinds: [String] = ["todo", "objective"]
        let statuses: [String] = ["doing", "open", "active"]
        XCTAssertEqual(Set(kinds.map(unscheduledKindWords)).count, kinds.count)
        XCTAssertEqual(Set(statuses.map(unscheduledStatusWords)).count, statuses.count)
        XCTAssertNotEqual(unscheduledWriterWords("owner"), unscheduledWriterWords("dot"))
        XCTAssertTrue((kinds.map(unscheduledKindWords) + statuses.map(unscheduledStatusWords)).allSatisfy { !$0.contains("_") && $0 != $0.lowercased() })
    }
}
