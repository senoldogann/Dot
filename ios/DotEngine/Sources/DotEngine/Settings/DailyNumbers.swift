import Foundation

/// The daily numbers of Settings › Maintenance › Speed (item 2305), as the web's `dailyrules.js` draws them: which of
/// the daemon's rows each line shows, its series over the days asked for, today's value and how it moved since
/// yesterday. Pure; the words and the figures are the app's.
public enum DailyUnit: String, Sendable {
    case seconds, share, count, rate, amount
}

public enum DailyGroup: String, Sendable, CaseIterable {
    case faster, smarter, smoother, cheaper
}

/// One line of the page: the row it reads (`name`, `dim`), how its value reads (a rate is the row's value over its `n`),
/// whether lower is better, and its group.
public struct DailyLine: Sendable, Hashable, Identifiable {
    public let id: String
    public let group: DailyGroup
    public let name: String
    public let dim: String
    public let unit: DailyUnit
    public let lowerIsBetter: Bool
}

/// The lines, in the order the page shows them: the web's `DAILY_LINES`.
public let dailyLines: [DailyLine] = [
    DailyLine(id: "firstText", group: .faster, name: "first_text_p50", dim: "", unit: .seconds, lowerIsBetter: true),
    DailyLine(id: "firstToken", group: .faster, name: "first_token_p50", dim: "", unit: .seconds, lowerIsBetter: true),
    DailyLine(id: "runDone", group: .faster, name: "run_done_p50", dim: "", unit: .seconds, lowerIsBetter: true),
    DailyLine(id: "gap", group: .faster, name: "gap_daemon_p95", dim: "", unit: .seconds, lowerIsBetter: true),
    DailyLine(id: "ready", group: .faster, name: "daemon_ready_max", dim: "", unit: .seconds, lowerIsBetter: true),
    DailyLine(id: "achieved", group: .smarter, name: "achieved_share", dim: "", unit: .share, lowerIsBetter: false),
    DailyLine(id: "stopped", group: .smarter, name: "ending", dim: "stopped", unit: .count, lowerIsBetter: true),
    DailyLine(id: "retries", group: .smarter, name: "retries", dim: "", unit: .count, lowerIsBetter: true),
    DailyLine(id: "steers", group: .smarter, name: "steers", dim: "", unit: .count, lowerIsBetter: true),
    DailyLine(id: "questions", group: .smarter, name: "questions", dim: "", unit: .count, lowerIsBetter: true),
    DailyLine(id: "stalls", group: .smoother, name: "stalls", dim: "", unit: .count, lowerIsBetter: true),
    DailyLine(id: "toolErrors", group: .smoother, name: "tool_errors", dim: "", unit: .rate, lowerIsBetter: true),
    DailyLine(id: "perDone", group: .cheaper, name: "tokens_per_done", dim: "", unit: .amount, lowerIsBetter: true),
    DailyLine(id: "cache", group: .cheaper, name: "cache_share", dim: "", unit: .share, lowerIsBetter: false),
]

/// How many days the page asks for.
public let dailyDays: Int = 14

public enum DailyVerdict: Sendable, Equatable {
    case better, worse, same
}

/// Today's value, yesterday's and how today stands against it; `delta` and `verdict` are nil when either is missing.
public struct DailyChange: Sendable, Equatable {
    public let now: Double?
    public let before: Double?
    public let delta: Double?
    public let verdict: DailyVerdict?
}

/// The value of `line` on each of the view's days, oldest first: nil for a day with no sample of it. A count on a day
/// that was read and has no row of it is 0 (the daemon writes no row of an ending none had).
public func dailySeries(_ view: DailyView, _ line: DailyLine) -> [Double?] {
    var found: [String: DailyRow] = [:]
    var read: Set<String> = []
    for row in view.rows {
        if row.name == "runs", row.dim.isEmpty { read.insert(row.day) }
        if row.name == line.name, row.dim == line.dim { found[row.day] = row }
    }
    return view.days.map { day -> Double? in
        guard let row = found[day] else { return line.unit == .count && read.contains(day) ? 0 : nil }
        if line.unit == .rate { return row.n > 0 ? row.value / Double(row.n) : nil }
        return row.value
    }
}

/// How today (the series' last value) stands against yesterday (the one before it).
public func dailyChange(_ series: [Double?], lowerIsBetter: Bool) -> DailyChange {
    let now: Double? = series.last ?? nil
    let before: Double? = series.count > 1 ? series[series.count - 2] : nil
    guard let now, let before else { return DailyChange(now: now, before: before, delta: nil, verdict: nil) }
    let delta: Double = now - before
    if abs(delta) < 1e-9 { return DailyChange(now: now, before: before, delta: 0, verdict: .same) }
    return DailyChange(now: now, before: before, delta: delta, verdict: (delta < 0) == lowerIsBetter ? .better : .worse)
}

/// The bars of a series: each value as a share of the largest (0 to 1), nil kept for a day with none.
public func dailyBars(_ series: [Double?]) -> [Double?] {
    let top: Double = series.compactMap { $0 }.max() ?? 0
    return series.map { value in value.map { top > 0 ? $0 / top : 0 } }
}
