import Charts
import DotEngine
import SwiftUI

/// A chart card a run showed (`show_cards`), drawn natively with Swift Charts in Dot's chart palette, as the web's
/// `chatcardchart.js` draws it: a line, bar, area, pie or scatter of up to six series, its title above, the legend when
/// there is more than one series (every slice of a pie). Its height is fixed, so the lazy transcript never measures it
/// twice; VoiceOver reads Swift Charts' own description and audio graph.
struct ShownChartCard: View {
    let chart: ShownChart

    var body: some View {
        let points: [ChartPoint] = ChartPoint.of(chart)
        VStack(alignment: .leading, spacing: Space.xs) {
            HStack(spacing: Space.xs) {
                Text(chart.title).textRole(.label).fontWeight(.medium).foregroundStyle(Tone.text)
                ExperimentalBadge()
            }
            ChartPlot(chart: chart, points: points)
                .frame(height: Self.plotHeight)
        }
        .padding(Space.m)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(Tone.nested, in: rounded(Radius.bubble))
        .accessibilityElement(children: .contain)
        .accessibilityIdentifier("shownChart")
    }

    static let plotHeight: CGFloat = 200
}

/// One value of the chart: its series (or a pie's slice) and where it stands.
struct ChartPoint: Identifiable, Equatable {
    let id: Int
    /// The legend's name: the series', or a pie slice's label.
    let group: String
    let label: String
    let position: Double?
    let value: Double

    /// The points of a chart in series order. A label repeated on the x axis is told apart by its place (" 2"), so that
    /// a category and a pie slice stay one each.
    static func of(_ chart: ShownChart) -> [ChartPoint] {
        let labels: [String] = distinct(chart.x.map(text))
        let numeric: Bool = chart.x.allSatisfy { if case .number = $0 { true } else { false } }
        if chart.kind == .pie, let values: [Double] = chart.series.first?.values {
            return zip(labels, values).enumerated().map { index, pair in
                ChartPoint(id: index, group: pair.0, label: pair.0, position: nil, value: pair.1)
            }
        }
        return chart.series.enumerated().flatMap { seriesIndex, series in
            series.values.enumerated().map { index, value in
                let position: Double? = if numeric, chart.kind != .bar, case .number(let n) = chart.x[index] { n } else { nil }
                return ChartPoint(
                    id: seriesIndex * ShownChartLimits.marks + index, group: series.name, label: labels[index], position: position,
                    value: value)
            }
        }
    }

    private static func text(_ mark: ShownChart.Mark) -> String {
        switch mark {
        case .label(let text): text
        case .number(let number): number.formatted(.number.notation(.compactName).precision(.significantDigits(1...4)))
        }
    }

    private static func distinct(_ labels: [String]) -> [String] {
        var seen: [String: Int] = [:]
        return labels.map { label in
            let count: Int = (seen[label] ?? 0) + 1
            seen[label] = count
            return count == 1 ? label : "\(label) \(count)"
        }
    }
}

/// The daemon's bound on a chart's marks (`_MAX_MARKS`), used to give every point a unique id.
enum ShownChartLimits {
    static let marks: Int = 60
}

private struct ChartPlot: View {
    let chart: ShownChart
    let points: [ChartPoint]

    var body: some View {
        let groups: [String] = chart.kind == .pie ? points.map(\.group) : chart.series.map(\.name)
        let plot = Chart(points) { point in
            mark(point)
        }
        .chartForegroundStyleScale(domain: groups, range: groups.indices.map(ChartPalette.color))
        .chartLegend(chart.kind == .pie || chart.series.count > 1 ? .visible : .hidden)
        .chartXAxis(chart.kind == .pie ? .hidden : .automatic)
        .chartYAxis(chart.kind == .pie ? .hidden : .automatic)
        switch (chart.kind == .pie ? nil : chart.xLabel, chart.kind == .pie ? nil : yAxisLabel) {
        case (let x?, let y?): plot.chartXAxisLabel(x).chartYAxisLabel(y)
        case (let x?, nil): plot.chartXAxisLabel(x)
        case (nil, let y?): plot.chartYAxisLabel(y)
        case (nil, nil): plot
        }
    }

    /// The y axis's words: its label and its unit, either alone, or none.
    private var yAxisLabel: String? {
        switch (chart.yLabel, chart.unit) {
        case (let label?, let unit?): "\(label) (\(unit))"
        case (let label?, nil): label
        case (nil, let unit?): unit
        case (nil, nil): nil
        }
    }

    @ChartContentBuilder
    private func mark(_ point: ChartPoint) -> some ChartContent {
        let series: PlottableValue<String> = .value(
            String(localized: "Series", comment: "VoiceOver: the name of a chart's series (or a pie's slice)"), point.group)
        let value: PlottableValue<Double> = .value(
            String(localized: "Value", comment: "VoiceOver: the value of a chart's point"), point.value)
        let axis: String = chart.xLabel ?? String(localized: "Category", comment: "VoiceOver: a chart's x axis when it has no name")
        switch chart.kind {
        case .pie:
            SectorMark(angle: value, innerRadius: .ratio(0.5), angularInset: 1)
                .foregroundStyle(by: series)
        case .bar:
            BarMark(x: .value(axis, point.label), y: value)
                .foregroundStyle(by: series)
                .position(by: series)
        case .line:
            if let position: Double = point.position {
                LineMark(x: .value(axis, position), y: value, series: series).foregroundStyle(by: series)
            } else {
                LineMark(x: .value(axis, point.label), y: value, series: series).foregroundStyle(by: series)
            }
        case .area:
            if let position: Double = point.position {
                AreaMark(x: .value(axis, position), y: value, series: series, stacking: .unstacked)
                    .foregroundStyle(by: series).opacity(0.35)
            } else {
                AreaMark(x: .value(axis, point.label), y: value, series: series, stacking: .unstacked)
                    .foregroundStyle(by: series).opacity(0.35)
            }
        case .scatter:
            PointMark(x: .value(axis, point.position ?? 0), y: value)
                .foregroundStyle(by: series)
        }
    }
}
