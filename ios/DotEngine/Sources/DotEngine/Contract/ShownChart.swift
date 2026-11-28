import Foundation

/// A chart card a run showed in the conversation (`show_cards`, a `cards_shown` event): the same bounds the daemon's
/// `Chart` model checks (`src/dotagent/tools/cards.py`), read again here so that a malformed card is left out rather than
/// drawn wrong.
public struct ShownChart: Sendable, Equatable {
    public enum Kind: String, Sendable, Equatable {
        case line, bar, area, pie, scatter
    }

    /// One x entry: a label, or a number (a scatter's coordinate; a number on a line or bar reads as its label).
    public enum Mark: Sendable, Equatable {
        case label(String)
        case number(Double)
    }

    public struct Series: Sendable, Equatable {
        public let name: String
        public let values: [Double]
    }

    public let title: String
    public let kind: Kind
    public let x: [Mark]
    public let series: [Series]
    public let xLabel: String?
    public let yLabel: String?
    public let unit: String?

    static let maxMarks: Int = 60
    static let maxSeries: Int = 6

    /// The chart cards of a `cards_shown` event, in their order; every other card and every malformed chart is left out.
    public static func charts(of event: EventRecord) -> [ShownChart] {
        guard event.kind == "cards_shown", let cards: [JSONValue] = event.data["cards"]?.array else { return [] }
        return cards.compactMap(ShownChart.init(card:))
    }

    init?(card: JSONValue) {
        guard card["kind"]?.string == "chart",
            let title: String = card["title"]?.string, !title.isEmpty,
            let kind: Kind = card["chart_type"]?.string.flatMap(Kind.init(rawValue:)),
            let marks: [JSONValue] = card["x"]?.array, (1...Self.maxMarks).contains(marks.count),
            let listed: [JSONValue] = card["series"]?.array, (1...Self.maxSeries).contains(listed.count)
        else { return nil }
        let x: [Mark] = marks.compactMap { mark in
            if let text: String = mark.string { return .label(text) }
            return mark.double.map(Mark.number)
        }
        let series: [Series] = listed.compactMap { entry in
            guard let name: String = entry["name"]?.string, let values: [JSONValue] = entry["values"]?.array else { return nil }
            let numbers: [Double] = values.compactMap(\.double).filter(\.isFinite)
            return numbers.count == values.count ? Series(name: name, values: numbers) : nil
        }
        guard x.count == marks.count, series.count == listed.count,
            series.allSatisfy({ $0.values.count == x.count }),
            Set(series.map(\.name)).count == series.count
        else { return nil }
        switch kind {
        case .scatter:
            guard x.allSatisfy({ if case .number = $0 { true } else { false } }) else { return nil }
        case .pie:
            guard series.count == 1, let values: [Double] = series.first?.values, values.allSatisfy({ $0 >= 0 }),
                values.reduce(0, +) > 0
            else { return nil }
        case .line, .bar, .area:
            break
        }
        self.title = title
        self.kind = kind
        self.x = x
        self.series = series
        xLabel = card["x_label"]?.string
        yLabel = card["y_label"]?.string
        unit = card["unit"]?.string
    }
}
