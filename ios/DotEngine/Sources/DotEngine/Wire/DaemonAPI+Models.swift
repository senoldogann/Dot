import Foundation

// The model catalog's own calls: pulling a model into the Ollama on the Mac (`routes_system.py`).

private struct PullBody: Encodable { let model: String }

extension DaemonAPI {
    /// `POST /api/models/ollama/pull` (item 2203): the Mac's Ollama starts pulling `model`; the pull runs on the Mac.
    public func pullOllamaModel(_ model: String) async throws(DaemonRequestError) -> OllamaPull {
        try await send("POST", "/api/models/ollama/pull", body: Self.json(PullBody(model: model)))
    }

    /// `GET /api/models/ollama/pulls`: the pulls the owner started, the latest first, with their progress.
    public func ollamaPulls() async throws(DaemonRequestError) -> [OllamaPull] {
        try await get("/api/models/ollama/pulls", query: [])
    }
}
