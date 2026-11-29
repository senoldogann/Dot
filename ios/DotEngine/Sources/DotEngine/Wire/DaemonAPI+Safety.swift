import Foundation

// The safety switches (item 2205), the context size of a model's runs (item 2206) and Dot.app's own settings (item
// 2207), as the web's `rules.js`, `keys.js` and `system.js` call them (`routes_system.py`, `routes_desktop_app.py`).

private struct SandboxBody: Encodable { let sandbox: Bool }

private struct JudgeBody: Encodable { let provider: String }

private struct StartAtLoginBody: Encodable {
    let startAtLogin: Bool

    enum CodingKeys: String, CodingKey { case startAtLogin = "start_at_login" }
}

private struct LanguageBody: Encodable { let language: String }

extension DaemonAPI {
    public func sandbox() async throws(DaemonRequestError) -> SandboxView { try await get("/api/shell/sandbox", query: []) }

    /// `PUT /api/shell/sandbox` on, from the next process on; off is refused to a phone's key (403, `context.phone`).
    public func switchSandboxOn() async throws(DaemonRequestError) -> SandboxView {
        try await send("PUT", "/api/shell/sandbox", body: Self.json(SandboxBody(sandbox: true)))
    }

    public func judge() async throws(DaemonRequestError) -> JudgeView { try await get("/api/judge", query: []) }

    /// `PUT /api/judge` on (TypeSafe), from the next judgment on; refused while its key is not set, and off is refused
    /// to a phone's key.
    public func switchJudgeOn() async throws(DaemonRequestError) -> JudgeView {
        try await send("PUT", "/api/judge", body: Self.json(JudgeBody(provider: "typesafe")))
    }

    /// `PUT /api/models/context`: the context size of `model`'s runs from its next run on, `nil` for the default; the
    /// answer is the model as the pickers show it.
    public func setContextSize(model: String, tokens: Int?) async throws(DaemonRequestError) -> ModelOption {
        try await send("PUT", "/api/models/context", body: Self.json(ContextSizeBody(model: model, tokens: tokens)))
    }

    public func desktopApp() async throws(DaemonRequestError) -> DesktopAppView { try await get("/api/desktop-app", query: []) }

    /// `PUT /api/desktop-app`: whether Dot.app opens at login; the shell writes or removes its login item within a second.
    public func setDesktopAppStartAtLogin(_ start: Bool) async throws(DaemonRequestError) -> DesktopAppView {
        try await send("PUT", "/api/desktop-app", body: Self.json(StartAtLoginBody(startAtLogin: start)))
    }

    /// `PUT /api/desktop-app`: the language of Dot.app's own words (`en` or `tr`).
    public func setDesktopAppLanguage(_ language: String) async throws(DaemonRequestError) -> DesktopAppView {
        try await send("PUT", "/api/desktop-app", body: Self.json(LanguageBody(language: language)))
    }
}
