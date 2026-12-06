import DotEngine
import XCTest

@testable import DotNext

/// Settings' pure parts (wave N3): the clock's formats, the web view's origin lock and sign-in address, a schedule's
/// line, the tokens' words, the diagnosis report (never the key), and the search index.
final class SettingsWordsTests: XCTestCase {
    private let english: Locale = Locale(identifier: "en_US")

    func testTheClockReadsInTheChosenFormat() throws {
        var calendar: Calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = .current
        let date: Date = try XCTUnwrap(calendar.date(from: DateComponents(year: 2026, month: 11, day: 24, hour: 14, minute: 5)))
        XCTAssertEqual(clockWords(date, format: .twentyFour, locale: english), "14:05")
        XCTAssertTrue(clockWords(date, format: .twelve, locale: english).hasPrefix("2:05"), clockWords(date, format: .twelve, locale: english))
        XCTAssertTrue(clockWords(date, format: .twelve, locale: english).contains("PM"))
    }

    func testOnlyTheMacsOwnOriginLoadsInTheWebView() throws {
        let origin: URL = try XCTUnwrap(URL(string: "https://mac.tail0.ts.net"))
        XCTAssertEqual(decideWebNavigation(url: try XCTUnwrap(URL(string: "https://mac.tail0.ts.net/#/settings/vault")), origin: origin), .allow)
        XCTAssertEqual(decideWebNavigation(url: try XCTUnwrap(URL(string: "https://evil.example/")), origin: origin), .openExternally)
        XCTAssertEqual(decideWebNavigation(url: try XCTUnwrap(URL(string: "http://mac.tail0.ts.net/")), origin: origin), .openExternally, "not the same scheme")
        XCTAssertEqual(decideWebNavigation(url: try XCTUnwrap(URL(string: "javascript:alert(1)")), origin: origin), .block)
        let loopback: URL = try XCTUnwrap(URL(string: "http://127.0.0.1:18765"))
        XCTAssertEqual(decideWebNavigation(url: try XCTUnwrap(URL(string: "http://127.0.0.1:18765/")), origin: loopback), .allow)
        XCTAssertEqual(decideWebNavigation(url: try XCTUnwrap(URL(string: "http://127.0.0.1:9999/")), origin: loopback), .openExternally, "another port")
    }

    func testThePageGetsTheKeyOnTheMacsOriginOnly() throws {
        let origin: URL = try XCTUnwrap(URL(string: "https://mac.tail0.ts.net"))
        let key: String = "phone.0123456789ab." + String(repeating: "A", count: 43)
        XCTAssertEqual(webAddress(origin: origin, route: "/settings/vault").absoluteString, "https://mac.tail0.ts.net/#/settings/vault")
        XCTAssertNil(webAddress(origin: origin, route: "/watch").query(), "the key is never in the address")
        let script: String = keyScript(origin: origin, key: key)
        XCTAssertTrue(script.hasPrefix(#"if (location.origin === "https:\/\/mac.tail0.ts.net")"#) || script.hasPrefix(#"if (location.origin === "https://mac.tail0.ts.net")"#), script)
        XCTAssertTrue(script.contains(#"localStorage.setItem("dot.token", "\#(key)")"#))
        XCTAssertFalse(keyScript(origin: origin, key: "x\"); alert(1); (\"").contains(#"alert(1); (""#), "a quote in a key cannot end the string")
    }

    func testAScheduleSaysPausedFailedOrItsNextRun() {
        let now: Date = Date(timeIntervalSince1970: 1_800_000_000)
        func schedule(enabled: Bool, status: String, failed: Int) -> ScheduleView {
            ScheduleView(
                record: ScheduleRecord(
                    id: "s", name: "Brief", cron: "0 8 * * *", runAt: nil, goal: "g", mode: "task", enabled: enabled, lastRunAt: now.timeIntervalSince1970 - 3600,
                    nextRunAt: now.timeIntervalSince1970 + 3600, lastStatus: status, options: ScheduleOptions(model: nil, effort: nil, approvals: nil, goalMode: nil, timezone: nil, watch: nil, command: nil),
                    runsFailedInRow: failed, threadId: nil),
                when: "Every day at 08:00", nextLocal: nil, lastLocal: nil, runAtInput: nil, zone: "Europe/Helsinki", agent: nil, lastResult: nil)
        }
        let app: Bundle = Bundle(for: AppBundleAnchor.self)
        func word(_ key: String.LocalizationValue) -> String { String(localized: key, bundle: app) }
        let paused: String = scheduleLine(schedule(enabled: false, status: "done", failed: 0), now: now, locale: english)
        XCTAssertTrue(paused.contains(word("Paused")), paused)
        XCTAssertTrue(paused.contains("1 hour ago"), "the last run, relative to the given now: \(paused)")
        XCTAssertFalse(paused.contains("in 1 hour"), "a paused one has no next run")
        let failed: String = scheduleLine(schedule(enabled: true, status: "failed", failed: 3), now: now, locale: english)
        XCTAssertTrue(failed.contains(word("Failed \(3) times in a row")), failed)
        let next: String = scheduleLine(schedule(enabled: true, status: "done", failed: 0), now: now, locale: english)
        XCTAssertTrue(next.hasPrefix(word("Every day at \("08:00")") + " · ") && next.contains("in 1 hour"), next)
    }

    func testARhythmReadsAsTheWebSaysIt() {
        let app: Bundle = Bundle(for: AppBundleAnchor.self)
        func word(_ key: String.LocalizationValue) -> String { String(localized: key, bundle: app) }
        XCTAssertEqual(rhythmWords(cron: "30 7 * * *", runAt: nil, locale: english), word("Every day at \("07:30")"))
        XCTAssertEqual(rhythmWords(cron: "0 */2 * * *", runAt: nil, locale: english), word("Every \(2) hours"))
        XCTAssertEqual(rhythmWords(cron: "*/15 * * * *", runAt: nil, locale: english), word("Every \(15) minutes"))
        XCTAssertEqual(rhythmWords(cron: "30 9 * * 1-5", runAt: nil, locale: english), word("Weekdays at \("09:30")"))
        XCTAssertEqual(rhythmWords(cron: "0 9 * * 1", runAt: nil, locale: english), word("Every \("Monday") at \("09:00")"))
        XCTAssertEqual(rhythmWords(cron: "30 18 * * 5,1,3", runAt: nil, locale: english), word("\("Mon, Wed, Fri") at \("18:30")"))
        XCTAssertEqual(rhythmWords(cron: "0 8,20 * * *", runAt: nil, locale: english), word("Every day at \("08:00, 20:00")"))
        XCTAssertNil(rhythmWords(cron: "0 9 1 * *", runAt: nil, locale: english), "a day of the month has no words: the daemon's stand")
        XCTAssertNil(rhythmWords(cron: nil, runAt: nil, locale: english))
    }

    func testACapThatDoesNotFitIsNoCap() {
        XCTAssertEqual(capTokens("300"), 300_000_000)
        XCTAssertNil(capTokens("9999999999999999"), "13+ digits overflow: no Save, no crash")
        XCTAssertNil(capTokens("-1"))
        XCTAssertNil(capTokens("abc"))
    }

    func testTokensReadAsTheWebSaysThem() {
        XCTAssertEqual(tokenWords(500_000_000, locale: english), "500M")
        XCTAssertEqual(tokenWords(4_000_000_000, locale: english), "4,000M")
        XCTAssertEqual(tokenWords(2_300_000, locale: english), "2.3M")
        XCTAssertEqual(tokenWords(45_000, locale: english), "45k")
    }

    func testTheReportNamesTheFailingHopAndNeverTheKey() {
        let probe: DiagnosisProbe = DiagnosisProbe(link: .up, health: .transport(code: -1003, millis: 30), status: .notRun, proof: .notRun)
        let run: DiagnosisRun = DiagnosisRun(probe: probe, diagnosis: diagnose(probe), trace: "ABCDEFGHIJ", at: Date(timeIntervalSince1970: 0))
        let report: String = diagnosisReport(run, host: "mac.tail0.ts.net", appVersion: "0.1 (1)", system: "iOS 27.2")
        XCTAssertTrue(report.contains("trace: ABCDEFGHIJ"))
        XCTAssertTrue(report.contains("- tailnet: FAILED"))
        XCTAssertTrue(report.contains("- key: not reached"))
        XCTAssertFalse(report.contains("phone."), "no key in the report")
    }

    func testTheSearchIndexFindsRulesByApprovalsAndMaintenanceByResume() {
        let index: [(SettingsEntry, SettingsPage)] = settingsIndex()
        let ids: (String) -> [String] = { query in searchSettings(query, in: index.map(\.0)).map(\.id) }
        XCTAssertEqual(ids("approvals").first, "rules")
        XCTAssertEqual(ids("resume"), ["maintenance"])
        XCTAssertEqual(ids("name"), ["profile"])
        XCTAssertEqual(ids("timestamps"), ["general"])
        // Every setting is on the phone too (owner's decision of 2026-11-29, items 2205-2214, which replaced PLAN §26).
        XCTAssertEqual(ids("imessage"), ["channels"])
        XCTAssertEqual(ids("sandbox"), ["rules"])
        XCTAssertTrue(ids("context").contains("models"))
        XCTAssertEqual(ids("engine").first, "web-search")
        XCTAssertEqual(ids("screenshot"), ["snapshots"])
        XCTAssertEqual(ids("licences"), ["licences"])
        XCTAssertTrue(ids("budget").contains("caps"))
        XCTAssertEqual(Set(index.map(\.0.id)).count, index.count, "every entry has its own id")
        XCTAssertEqual(ids("passwords").first, "vault", "item 2118")
        // Item 2651: Skills is found, a page of the stack.
        XCTAssertEqual(ids("skills").first, "skills")
        XCTAssertEqual(index.first { $0.0.id == "skills" }?.1, .skills)
    }

    /// Item 2649: the pages Access holds are found under Access, and a result opens over Access; the others alone.
    func testThePagesAccessHoldsAreFoundUnderAccess() {
        let index: [(SettingsEntry, SettingsPage)] = settingsIndex()
        let held: [String] = ["mac", "rules", "memory", "vault", "plugins", "browser"]
        for id in held {
            let found: (SettingsEntry, SettingsPage)? = index.first { $0.0.id == id }
            XCTAssertEqual(found?.0.path, "Access", id)
            XCTAssertEqual(found.map { settingsTrail($0.1) }, found.map { [.access, $0.1] }, id)
        }
        XCTAssertEqual(Set(index.filter { $0.0.path == "Access" }.map(\.0.id)), Set(held))
        XCTAssertEqual(settingsTrail(.models), [.models])
        XCTAssertEqual(settingsTrail(.access), [.access])
        XCTAssertEqual(searchSettings("chrome", in: index.map(\.0)).first?.id, "browser")
    }

    /// Item 2118: a vault item's row says what the web's row says, and never more than the daemon listed.
    func testAVaultRowSaysWhatTheWebsRowSays() {
        func item(_ kind: VaultKind, label: String, username: String?, brand: String?, nickname: String?, fields: [String: String]) -> VaultItem {
            VaultItem(id: "v", kind: kind, label: label, website: nil, username: username, brand: brand, last4: "4242", nickname: nickname, fields: fields, createdAt: 0, updatedAt: 0)
        }
        XCTAssertEqual(vaultRowWords(item(.login, label: "github.com", username: nil, brand: nil, nickname: nil, fields: [:])).sub, "No username")
        let travel: (title: String, sub: String) = vaultRowWords(item(.card, label: "Travel", username: nil, brand: "visa", nickname: "Travel", fields: [:]))
        XCTAssertEqual(travel.title, "Travel")
        XCTAssertEqual(travel.sub, "Visa •••• 4242")
        XCTAssertEqual(vaultRowWords(item(.card, label: "x", username: nil, brand: "amex", nickname: nil, fields: [:])).title, "American Express •••• 4242")
        let home: VaultItem = item(.contact, label: "Home", username: nil, brand: nil, nickname: nil, fields: ["email": "a@b.fi", "city": "Oulu", "name": "Ş D", "country": "Finland"])
        XCTAssertEqual(vaultRowWords(home).sub, "Ş D · Oulu · Finland", "the first three details in the form's order")
    }

    /// Item 2088: the other-family check offers a model whose lineage is known and that answers review questions (the
    /// Claude plan does, Zen's free models do not), as the daemon's route takes it.
    func testTheOtherFamilyCheckOffersOnlyModelsOfAKnownFamily() throws {
        let decoded: (String) throws -> [ModelOption] = { json in try JSONDecoder().decode([ModelOption].self, from: Data(json.utf8)) }
        let options: [ProviderModels] = [
            ProviderModels(
                provider: "openrouter",
                models: try decoded(#"[{"ref":"openrouter:kimi","label":"Kimi","efforts":[],"tools":true,"family":"kimi"},{"ref":"openrouter:odd","label":"Odd","efforts":[],"tools":true}]"#),
                error: nil),
            ProviderModels(provider: "claude_code", models: try decoded(#"[{"ref":"claude_code:opus","label":"Opus","efforts":[],"tools":true,"family":"claude"}]"#), error: nil),
            ProviderModels(provider: "opencode", models: try decoded(#"[{"ref":"opencode:big","label":"Big","efforts":[],"tools":true,"family":"glm"}]"#), error: nil),
        ]
        let offered: [String] = modelCandidates(options, for: .otherFamilyCheck).flatMap { $0.models.map(\.ref) }
        XCTAssertEqual(offered, ["openrouter:kimi", "claude_code:opus"])
        XCTAssertEqual(TaskKindRow.all.map(\.kind), ["security", "quick", "deep", "writing", "code"], "the web's order")
        XCTAssertEqual(
            modelCandidates(options, for: .singleQuestion).flatMap { $0.models.map(\.ref) }, ["openrouter:kimi", "openrouter:odd", "claude_code:opus"],
            "the bot instructions writer takes any model that answers one question (item 2149)")
    }

    /// Item 2114: the automatic check asks, for tasks on the main model, the first of the review model, the fallbacks and
    /// the task models of another known family that answers review questions, as the daemon and the web pick it.
    func testTheAutomaticCheckPicksTheFirstModelOfAnotherFamily() throws {
        let decoded: (String) throws -> [ModelOption] = { json in try JSONDecoder().decode([ModelOption].self, from: Data(json.utf8)) }
        let options: [ProviderModels] = [
            ProviderModels(provider: "opencode_go", models: try decoded(#"[{"ref":"opencode_go:deepseek","label":"DeepSeek","efforts":[],"tools":true,"family":"deepseek"}]"#), error: nil),
            ProviderModels(provider: "claude_code", models: try decoded(#"[{"ref":"claude_code:opus","label":"Opus","efforts":[],"tools":true,"family":"claude"}]"#), error: nil),
            ProviderModels(provider: "opencode", models: try decoded(#"[{"ref":"opencode:kimi","label":"Kimi","efforts":[],"tools":true,"family":"kimi"}]"#), error: nil),
            ProviderModels(provider: "google", models: try decoded(#"[{"ref":"google:gemini","label":"Gemini","efforts":[],"tools":true,"family":"gemini"}]"#), error: nil),
        ]
        let config: (String, String, [String]) throws -> ModelsConfig = { main, review, standby in
            let list: String = standby.map { "\"\($0)\"" }.joined(separator: ",")
            let json: String = #"{"main":"\#(main)","vision":"","fast":"","review":"\#(review)","effort":"medium","helpers":[],"standby":[\#(list)],"check_other_family":""}"#
            return try JSONDecoder().decode(ModelsConfig.self, from: Data(json.utf8))
        }
        XCTAssertEqual(otherFamilyPick(try config("opencode_go:deepseek", "claude_code:opus", []), in: options), OtherFamilyPick(family: "deepseek", pick: "claude_code:opus"))
        XCTAssertEqual(otherFamilyPick(try config("claude_code:opus", "claude_code:opus", ["opencode:kimi", "google:gemini"]), in: options).pick, "google:gemini")
        XCTAssertEqual(otherFamilyPick(try config("claude_code:opus", "claude_code:opus", ["opencode:kimi"]), in: options), OtherFamilyPick(family: "claude", pick: ""))
        XCTAssertEqual(otherFamilyPick(try config("ollama:local", "claude_code:opus", []), in: options), OtherFamilyPick(family: nil, pick: ""))
    }

    func testTheResultsOfTasksSayWhatEndedDoneWhatAVerifiedResultCostAndWhatQuietRunsSaved() {
        let locale: Locale = Locale(identifier: "en_US")
        let cost: CostEstimate = CostEstimate(usd: 0.3, pricedUsd: 0.3, unknownModels: [], planModels: [], pricesAt: 1)
        let week: RunResults = RunResults(scheduleId: nil, runs: 4, verified: 3, tokens: 3_000_000, quiet: 2, savedTokens: 1_500_000, cost: cost)
        XCTAssertEqual(resultsWords(week, locale: locale), "3 of 4 tasks done · A verified result: 1M word pieces, ~$0.10 · 2 scheduled checks with no changes, ~1.5M word pieces saved")
        let none: RunResults = RunResults(scheduleId: nil, runs: 0, verified: 0, tokens: 0, quiet: 0, savedTokens: 0, cost: nil)
        XCTAssertEqual(resultsWords(none, locale: locale), "No task ended")
        XCTAssertEqual(perResultCost(CostEstimate(usd: 0, pricedUsd: 0, unknownModels: [], planModels: ["claude_code:opus"], pricesAt: 1), verified: 2), "on a plan")
        XCTAssertEqual(perResultCost(CostEstimate(usd: nil, pricedUsd: 0, unknownModels: ["?"], planModels: [], pricesAt: 1), verified: 2), "cost unknown")
        XCTAssertEqual(watchedSources(" https://a.example/x \n\nmail\n"), ["https://a.example/x", "mail"])
    }

    func testAnOfferToWatchASourceSaysWhatTheRunsFoundAndWhatItWouldRead() {
        let mail: IdleSchedule = IdleSchedule(scheduleId: "sch_1", name: "Inbox check", quiet: 5, looked: 6, sources: ["mail"], kind: "mail")
        XCTAssertEqual(idleOfferWords(mail), "This routine found nothing new in 5 of its last 6 tasks; run it only when something changes?")
        XCTAssertTrue(idleSourceWords(mail).contains("inboxes of the mail accounts signed in"))
        let pages: IdleSchedule = IdleSchedule(
            scheduleId: "sch_3", name: "Jobs", quiet: 4, looked: 6, sources: ["https://example.com/jobs.rss", "https://example.com/b"], kind: "page")
        XCTAssertEqual(
            idleSourceWords(pages), "Each time, Dot first reads, with no model: https://example.com/jobs.rss, https://example.com/b. It runs only when something there changed.")
    }
}
