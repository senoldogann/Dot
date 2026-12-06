import DotEngine
import XCTest

@testable import DotNext

/// Issue 1866: a pie's legend and its slices take their colours from the slice's place, never from its label, so slices
/// whose labels repeat stay distinct; the labels are the owner's, as the web's legend in `chatcardchart.js` lists them.
final class ChartCardTests: XCTestCase {
    private func chart(_ kind: String, x: [JSONValue], values: [JSONValue]) throws -> ShownChart {
        let card: JSONValue = .object([
            "kind": .string("chart"), "title": .string("Sales"), "chart_type": .string(kind), "x": .array(x),
            "series": .array([.object(["name": .string("2026"), "values": .array(values)])]),
        ])
        let event: EventRecord = EventRecord(
            id: 1, runId: "run_1", ts: 1, kind: "cards_shown", data: ["version": .int(1), "cards": .array([card])])
        return try XCTUnwrap(ShownChart.charts(of: event).first)
    }

    /// The failing sequence's labels: "Sales", "Sales", "Sales 2". The second used to be suffixed "Sales 2", the third's
    /// own label, which left two slices one colour key though the legend gave each its own.
    func testAPiesRepeatedLabelsKeepTheOwnersWordsAndEverySliceItsOwnPlace() throws {
        let pie: ShownChart = try chart(
            "pie", x: [.string("Sales"), .string("Sales"), .string("Sales 2")], values: [.int(2), .int(3), .int(5)])
        let points: [ChartPoint] = ChartPoint.of(pie)
        XCTAssertEqual(points.map(\.group), ["Sales", "Sales", "Sales 2"], "the card's x, as the web's legend lists it")
        XCTAssertEqual(points.map(\.id), [0, 1, 2], "each slice's place in the palette")
        let legend: [ChartLegendEntry] = ChartLegendEntry.of(pie)
        XCTAssertEqual(legend.map(\.name), points.map(\.group), "the legend names every slice as the owner does")
        XCTAssertEqual(legend.map(\.id), points.map(\.id), "the swatch beside a slice is the colour the plot fills it with")
    }

    /// A category axis keeps telling repeated labels apart by their place, as it did.
    func testACategoryRepeatedOnALineIsStillToldApartByItsPlace() throws {
        let line: ShownChart = try chart("line", x: [.string("Jan"), .string("Jan")], values: [.int(1), .int(2)])
        XCTAssertEqual(ChartPoint.of(line).map(\.label), ["Jan", "Jan 2"])
    }
}
