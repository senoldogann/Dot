import Foundation

// The routes a bot's profile pauses, hides and starts it fresh with (`routes_agents.py`). Pausing and resuming an agent is
// the owner's own tap, made once, and the screen that made it shows the failure.

extension DaemonAPI {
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

    /// The work orders the lead handed out (`GET /api/work-orders`, item 907).
    public func workOrders() async throws(DaemonRequestError) -> [WorkOrderView] {
        try await get("/api/work-orders", query: [])
    }

    /// The owner's answer to an escalated work order (`POST /api/work-orders/{id}/answer`, item 3047): back to the
    /// lead's review with those words, or dropped.
    public func answerWorkOrder(_ id: String, answer: WorkOrderAnswer) async throws(DaemonRequestError) -> WorkOrder {
        try await send("POST", "/api/work-orders/\(id)/answer", body: Self.json(answer))
    }
}
