import Foundation

// The routes of items 2211-2214 (`routes_data.py`, `routes_system.py`, `routes_harness.py`, `routes_snapshots.py`,
// `routes_about.py`).

private struct OwnerLinesBody: Encodable { let lines: [String] }

private struct StepTimeBody: Encodable {
    let stepTime: String

    enum CodingKeys: String, CodingKey { case stepTime = "step_time" }
}

private struct SnapshotSwitchBody: Encodable {
    let key: String
    let value: Bool
}

private struct SnapshotSoundBody: Encodable {
    let key: String
    let value: String
}

extension DaemonAPI {
    public func ownerSection() async throws(DaemonRequestError) -> OwnerSection { try await get("/api/memories/owner", query: []) }

    /// `PUT /api/memories/owner`: the owner's own lines, all of them; Dot's lines stay as they are.
    public func setOwnerLines(_ lines: [String]) async throws(DaemonRequestError) -> OwnerSection {
        try await send("PUT", "/api/memories/owner", body: Self.json(OwnerLinesBody(lines: lines)))
    }

    public func skillsElsewhere() async throws(DaemonRequestError) -> FoundElsewhere { try await get("/api/skills/elsewhere", query: []) }

    /// `PUT /api/skills/elsewhere` for a skill: copied into Dot's skills folder, or taken back.
    public func setSkillElsewhere(agent: String, name: String, added: Bool) async throws(DaemonRequestError) -> FoundElsewhere {
        try await send("PUT", "/api/skills/elsewhere", body: Self.json(ElsewhereChange(kind: "skill", agent: agent, name: name, added: added)))
    }

    /// `PUT /api/skills/elsewhere` taking back a server the owner added on the Mac (adding one is refused to a phone).
    public func removeServerElsewhere(agent: String, name: String) async throws(DaemonRequestError) -> FoundElsewhere {
        try await send("PUT", "/api/skills/elsewhere", body: Self.json(ElsewhereChange(kind: "server", agent: agent, name: name, added: false)))
    }

    /// `GET /api/harness?limit=1`, for when the night runs.
    public func harnessSchedule() async throws(DaemonRequestError) -> HarnessSchedule {
        try await get("/api/harness", query: [URLQueryItem(name: "limit", value: "1")])
    }

    /// `PUT /api/harness/schedule`: a time of day ("04:10") or "off".
    public func setHarnessStepTime(_ stepTime: String) async throws(DaemonRequestError) -> HarnessSchedule {
        try await send("PUT", "/api/harness/schedule", body: Self.json(StepTimeBody(stepTime: stepTime)))
    }

    public func snapshots() async throws(DaemonRequestError) -> SnapshotsView { try await get("/api/snapshots", query: []) }

    public func setSnapshotSwitch(_ key: SnapshotSwitch, on: Bool) async throws(DaemonRequestError) -> SnapshotsView {
        try await send("POST", "/api/snapshots/settings", body: Self.json(SnapshotSwitchBody(key: key.rawValue, value: on)))
    }

    /// The sound of a capture: one of `SnapshotsView.sounds`.
    public func setSnapshotSound(_ sound: String) async throws(DaemonRequestError) -> SnapshotsView {
        try await send("POST", "/api/snapshots/settings", body: Self.json(SnapshotSoundBody(key: "sound", value: sound)))
    }

    /// `GET /api/diagnostics/speed`: `window` is `24h` or `7d`.
    public func speed(window: String) async throws(DaemonRequestError) -> SpeedTable {
        try await get("/api/diagnostics/speed", query: [URLQueryItem(name: "window", value: window)])
    }

    /// `GET /api/diagnostics/daily` (item 2305): the daily numbers of the last `days` days, today's read now.
    public func daily(days: Int) async throws(DaemonRequestError) -> DailyView {
        try await get("/api/diagnostics/daily", query: [URLQueryItem(name: "days", value: String(days))])
    }

    public func licences() async throws(DaemonRequestError) -> LicencesView { try await get("/api/licences", query: []) }
}
