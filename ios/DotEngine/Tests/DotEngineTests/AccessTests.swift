import XCTest

@testable import DotEngine

/// Items 2622 and 2623: Access's answer as the daemon writes it, the report as the daemon reads it, and the state of a
/// permission as `dotagent.phone.access.permission_state` says it.
final class AccessTests: XCTestCase {
    func testTheAnswerReadsAsTheDaemonWritesIt() throws {
        let json: String = #"""
            {"rows":[{"id":"plugins","state":"added","count":25,"mode":null},{"id":"asks","state":"mode","count":null,"mode":"ask"},
            {"id":"contacts","state":"limited","count":null,"mode":null},{"id":"browser","state":"a_new_state","count":null,"mode":null}],
            "to_check":2,"phone":{"name":"iPhone","at":1800000000.5,"stale":false}}
            """#
        let view: AccessView = try JSONDecoder().decode(AccessView.self, from: Data(json.utf8))
        XCTAssertEqual(view.row(.plugins), AccessRow(id: "plugins", state: .added, count: 25, mode: nil))
        XCTAssertEqual(view.row(.asks)?.mode, "ask")
        XCTAssertEqual(view.row(.contacts)?.state, .limited)
        XCTAssertEqual(view.row(.browser)?.state, .other("a_new_state"), "a newer Mac's state is not taken for a known one")
        XCTAssertNil(view.row(.mail))
        XCTAssertEqual(view.toCheck, 2)
        XCTAssertEqual(view.phone?.name, "iPhone")
    }

    func testTheReportIsWrittenAsTheDaemonReadsIt() throws {
        let report: AccessReport = AccessReport(calendars: .writeOnly, reminders: .notAsked, contacts: .limited, location: .approximate)
        let written: [String: String] = try JSONDecoder().decode([String: String].self, from: JSONEncoder().encode(report))
        XCTAssertEqual(written, ["calendars": "write_only", "reminders": "not_asked", "contacts": "limited", "location": "approximate"])
    }

    func testAPermissionsStateAndWhetherItIsAStep() {
        XCTAssertEqual(AccessState.of(.allowed, given: .whileOpen), .whileOpen)
        XCTAssertEqual(AccessState.of(.notAsked, given: .connected), .connect)
        XCTAssertEqual(AccessState.of(.denied, given: .connected), .offInSettings)
        XCTAssertTrue(AccessState.connect.isStep && AccessState.offInSettings.isStep && AccessState.onMac.isStep)
        XCTAssertFalse(AccessState.connected.isStep || AccessState.limited.isStep || AccessState.restricted.isStep)
    }
}
