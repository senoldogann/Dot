import Foundation

/// How a helper run stands, as every helper row of the phone says it (plan §18): it works, it waits on the owner, the
/// owner pressed Stop and it has not ended yet, or how it ended.
public enum HelperPhase: String, Sendable, Equatable, CaseIterable {
    case working
    case waitingOnYou
    case stopping
    case done
    case failed
    case stopped

    /// Whether the run still goes: its clock runs and it can be stopped.
    public var isLive: Bool { self == .working || self == .waitingOnYou }
}

/// The phase of a helper from the daemon's run status (`queued`, `running`, `ending`, `blocked`, `failed`,
/// `cancelled`, `done`). Pure.
public func helperPhase(_ status: String) -> HelperPhase {
    switch status {
    case "running", "queued", "ending": .working
    case "blocked": .waitingOnYou
    case "failed": .failed
    case "cancelled": .stopped
    default: .done
    }
}

/// What one helper row shows, in no language yet (the app puts the words on it): its title, how it stands, its clock's
/// start and end (`endedAt` `nil` while it works), its provider (for the mark), the model's label from the daemon's list
/// (its id when the list does not hold it), its reasoning level and the step it is at while it works.
public struct HelperRowFacts: Sendable, Equatable, Identifiable {
    public let id: String
    public let thread: String
    public let title: String
    public let phase: HelperPhase
    public let startedAt: Date
    public let endedAt: Date?
    public let provider: String
    public let modelLabel: String
    public let effort: String?
    public let step: HelperStep?
}

/// The facts of `helper`'s row: the in-chat group, This chat › Helpers and the Agents sheet all draw these, so the three
/// say the same (owner 2026-11-28). A live helper whose Stop the owner pressed (`stopsAsked` holds its run) is
/// `.stopping` until its status says it ended; an ended one's clock stops at its end (its start when the daemon gave
/// none). Pure.
public func helperRowFacts(_ helper: HelperView, stopsAsked: Set<String>, models: [ProviderModels]) -> HelperRowFacts {
    let read: HelperPhase = helperPhase(helper.status)
    let phase: HelperPhase = read.isLive && stopsAsked.contains(helper.runId) ? .stopping : read
    let ref: String = helper.provider + ":" + helper.model
    let label: String = models.flatMap(\.models).first { $0.ref == ref }?.label ?? helper.model
    let started: Date = Date(timeIntervalSince1970: helper.startedAt)
    let ended: Date? = read.isLive ? nil : Date(timeIntervalSince1970: helper.finishedAt ?? helper.startedAt)
    let effort: String? = helper.effort.flatMap { $0.isEmpty ? nil : $0 }
    return HelperRowFacts(
        id: helper.runId, thread: helper.threadId, title: helper.shortTitle, phase: phase, startedAt: started, endedAt: ended,
        provider: helper.provider, modelLabel: label, effort: effort, step: read.isLive ? helper.step : nil)
}

/// What a run's cost says in one figure (the header of This chat › Cost), as the web's Cost card says it
/// (`usagewords.costWords`, item 1856): dollars, with "+ plan" when part ran on a subscription; "on a plan" when all of
/// it did; unknown when a model has no known price or before any prices were fetched; and, from a daemon that gives no
/// estimate, the tokens in and out, which is what Dot counted then.
public enum RunCostLine: Sendable, Equatable {
    case dollars(Double, plusPlan: Bool)
    case onPlan
    case unknown
    case noPricesYet
    case tokens(Int)
}

/// The one figure of `costs`. Pure.
public func runCostLine(_ costs: RunCosts) -> RunCostLine {
    guard let cost = costs.cost else { return .tokens(costs.stats.inputTokens + costs.stats.outputTokens) }
    guard let usd = cost.usd else { return cost.pricesAt == nil ? .noPricesYet : .unknown }
    let plan: Bool = !cost.planModels.isEmpty
    if plan && usd == 0 { return .onPlan }
    return .dollars(usd, plusPlan: plan)
}

/// Dollars as the web says them (`usagewords.dollars`): "$0" for none, "<$0.01" under a cent, else two decimals
/// ("$0.42", "$12.30"). Pure.
public func dollarWords(_ usd: Double) -> String {
    if usd == 0 { return "$0" }
    if usd < 0.01 { return "<$0.01" }
    return String(format: "$%.2f", locale: Locale(identifier: "en_US_POSIX"), usd)
}
