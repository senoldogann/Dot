import DotEngine
import XCTest

@testable import DotNext

/// The routine agenda (items 2859 and 2875): the wire shape decodes, a day and the window read as words, and a run says its time, that
/// it is scheduled, its bot, what may stop it and what it overlaps, as the web's section does.
final class RoutineAgendaTests: XCTestCase {
    private let english: Locale = Locale(identifier: "en_US")

    private func run(bot: String? = nil, cautions: [String] = [], overlaps: [String] = []) -> AgendaRun {
        AgendaRun(scheduleId: "s1", name: "Digest", bot: bot, at: 1_800_000_000, time: "09:00", state: "scheduled", cautions: cautions, overlaps: overlaps)
    }

    func testTheWireShapeDecodes() throws {
        let json: String = """
            {"zone":"Europe/Istanbul","held_awake":false,"catch_up_s":21600,"overlap_s":300,"more":["Busy"],
             "days":[{"date":"2027-01-15","runs":[{"schedule_id":"s1","name":"Backup","bot":"Triage","at":1800000600.0,"time":"03:10",
             "state":"scheduled","cautions":["watch","asleep"],"overlaps":["Digest"]}]}]}
            """
        let decoded: RoutineAgenda = try JSONDecoder().decode(RoutineAgenda.self, from: Data(json.utf8))
        XCTAssertEqual(decoded.zone, "Europe/Istanbul")
        XCTAssertFalse(decoded.heldAwake)
        XCTAssertEqual(decoded.catchUpS, 21_600)
        XCTAssertEqual(decoded.overlapS, 300)
        XCTAssertEqual(decoded.more, ["Busy"])
        XCTAssertEqual(decoded.days.first?.id, "2027-01-15")
        let first: AgendaRun? = decoded.days.first?.runs.first
        XCTAssertEqual(first?.scheduleId, "s1")
        XCTAssertEqual(first?.bot, "Triage")
        XCTAssertEqual(first?.cautions, ["watch", "asleep"])
        XCTAssertEqual(first?.overlaps, ["Digest"])
    }

    func testADayReadsAsThatDateWhereverThePhoneIs() {
        let day: String = agendaDayWords("2027-01-15", locale: english)
        XCTAssertTrue(day.contains("Friday") && day.contains("15"), day)
        XCTAssertEqual(agendaDayWords("not a date", locale: english), "not a date")
    }

    func testChangingLocaleNeverReusesThePreviousLanguage() {
        let turkish = Locale(identifier: "tr_TR")
        let names = ["Backup", "Report"]
        let day = agendaDayWords("2027-01-15", locale: english)
        let list = agendaNames(names, locale: english)
        XCTAssertNotEqual(agendaDayWords("2027-01-15", locale: turkish), day)
        XCTAssertNotEqual(agendaNames(names, locale: turkish), list)
        XCTAssertEqual(agendaDayWords("2027-01-15", locale: english), day)
        XCTAssertEqual(agendaNames(names, locale: english), list)
    }

    func testTheWindowReadsInHoursAndMinutes() {
        XCTAssertTrue(agendaWindowWords(seconds: 21_600, locale: english).hasPrefix("6"))
        XCTAssertTrue(agendaWindowWords(seconds: 21_600, locale: english).contains("hour"))
        XCTAssertTrue(agendaWindowWords(seconds: 600, locale: english).contains("minute"))
    }

    func testARunSaysItsTimeThatItIsScheduledAndItsBot() {
        let app: Bundle = Bundle(for: AppBundleAnchor.self)
        func word(_ key: String.LocalizationValue) -> String { String(localized: key, bundle: app) }
        XCTAssertEqual(agendaRunLine(run(bot: "Triage")), ["09:00", word("Scheduled"), word("as \("Triage")")].joined(separator: " · "))
        XCTAssertEqual(agendaRunLine(run()), ["09:00", word("Scheduled"), word("Dot")].joined(separator: " · "))
    }

    func testWhatMayStopARunAndWhatItOverlapsHaveTheirOwnWords() {
        let app: Bundle = Bundle(for: AppBundleAnchor.self)
        func word(_ key: String.LocalizationValue) -> String { String(localized: key, bundle: app) }
        let kinds: [String] = ["watch", "check", "asleep"]
        XCTAssertEqual(Set(kinds.map(agendaCautionWords)).count, kinds.count)
        XCTAssertTrue(kinds.map(agendaCautionWords).allSatisfy { !$0.contains("_") && $0 != $0.lowercased() })
        XCTAssertNil(agendaOverlapLine(run(), locale: english))
        XCTAssertEqual(agendaOverlapLine(run(overlaps: ["Backup", "Report"]), locale: english), word("Overlaps \("Backup and Report")"))
    }

    func testTheNoteSaysWhetherDotKeepsTheMacAwake() {
        let held: RoutineAgenda = RoutineAgenda(zone: "UTC", days: [], more: [], heldAwake: true, catchUpS: 21_600, overlapS: 300)
        let free: RoutineAgenda = RoutineAgenda(zone: "UTC", days: [], more: [], heldAwake: false, catchUpS: 21_600, overlapS: 300)
        XCTAssertNotEqual(agendaNote(held, locale: english), agendaNote(free, locale: english))
        XCTAssertTrue(agendaNote(held, locale: english).contains("6"))
    }
}
