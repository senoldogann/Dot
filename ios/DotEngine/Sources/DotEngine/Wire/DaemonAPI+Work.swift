import Foundation

// The routes a bot's profile reads for its work and pauses it with (`routes_agents.py`). The web lists work orders,
// objectives and the team's messages without writing them, so the phone only reads; pausing and resuming an agent is the
// owner's own tap, made once, and the screen that made it shows the failure.

extension DaemonAPI {
    /// The work orders the lead handed out: the open ones first, then the newest that were accepted or cancelled.
    public func workOrders() async throws(DaemonRequestError) -> [WorkOrderView] { try await get("/api/work-orders", query: []) }

    /// The owner's objectives: the active ones, then those done or let go.
    public func objectives() async throws(DaemonRequestError) -> [ObjectiveRecord] { try await get("/api/objectives", query: []) }

    /// Today's messages between agents, oldest first.
    public func team() async throws(DaemonRequestError) -> TeamView { try await get("/api/team", query: []) }

    /// Pauses the agent (`POST /api/agents/{id}/pause`, item 465): its schedules start nothing by themselves until it is resumed.
    /// Dot is refused by the daemon (422).
    public func pauseAgent(_ id: String) async throws(DaemonRequestError) -> AgentRecord {
        try await send("POST", "/api/agents/\(id)/pause", body: nil)
    }

    /// Hides the agent from the lists (`POST /api/agents/{id}/hide`, item 2465): its schedules, watchers and runs go on.
    /// Dot is refused by the daemon (422).
    public func hideAgent(_ id: String) async throws(DaemonRequestError) -> AgentRecord {
        try await send("POST", "/api/agents/\(id)/hide", body: nil)
    }

    /// Brings a hidden agent back into the lists (`POST /api/agents/{id}/unhide`).
    public func unhideAgent(_ id: String) async throws(DaemonRequestError) -> AgentRecord {
        try await send("POST", "/api/agents/\(id)/unhide", body: nil)
    }

    /// Starts fresh with a bot (`POST /api/agents/{id}/fresh`, item 2608; Dot's id `dot`): its main chat's pointer names no
    /// chat, and nothing is deleted. The bot opens on an empty chat, whose first message starts its new main chat.
    public func startFresh(_ id: String) async throws(DaemonRequestError) -> FreshChat {
        try await send("POST", "/api/agents/\(id)/fresh", body: nil)
    }

    /// Lets a paused agent's schedules fire again (`POST /api/agents/{id}/resume`).
    public func resumeAgent(_ id: String) async throws(DaemonRequestError) -> AgentRecord {
        try await send("POST", "/api/agents/\(id)/resume", body: nil)
    }
}
