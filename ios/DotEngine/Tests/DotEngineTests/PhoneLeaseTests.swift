import XCTest

@testable import DotEngine

/// Item 2334: the handover of the iPhone as the daemon writes it (`dotagent.server.routes_phone_lease`) and the bodies
/// the phone sends.
final class PhoneLeaseTests: XCTestCase {
    private func decoded(_ json: String) throws -> PhoneLease { try JSONDecoder().decode(PhoneLease.self, from: Data(json.utf8)) }

    func testTheHandoverReadsAsTheDaemonWritesIt() throws {
        let asked: PhoneLease = try decoded(
            #"{"enabled":true,"take":"ask","held":null,"asked":{"ask_id":"a1","run_id":"run_1","thread_id":"thr_1","chat":"Book a table","minutes":10,"tainted":true}}"#)
        XCTAssertEqual(asked.take, .ask)
        XCTAssertNil(asked.held)
        XCTAssertEqual(asked.asked, PhoneAsked(askId: "a1", runId: "run_1", threadId: "thr_1", chat: "Book a table", minutes: 10, tainted: true))
        let held: PhoneLease = try decoded(#"{"enabled":true,"take":"idle_then_ask","held":{"run_id":"run_1","left_s":540,"given":"asked"},"asked":null}"#)
        XCTAssertEqual(held.take, .idleThenAsk)
        XCTAssertEqual(held.held, PhoneHeld(runId: "run_1", leftS: 540, given: "asked"))
        let off: PhoneLease = try decoded(#"{"enabled":false,"take":null,"held":null,"asked":null}"#)
        XCTAssertFalse(off.enabled)
        XCTAssertThrowsError(try decoded(#"{"enabled":true,"take":"always","held":null,"asked":null}"#), "a rule this app does not know is not guessed at")
    }

    func testTheBodiesAreWrittenAsTheDaemonReadsThem() throws {
        let answer: [String: JSONValue] = try JSONDecoder().decode([String: JSONValue].self, from: DaemonAPI.json(PhoneLeaseAnswer(allow: true)))
        XCTAssertEqual(answer, ["allow": .bool(true)])
        let take: [String: JSONValue] = try JSONDecoder().decode([String: JSONValue].self, from: DaemonAPI.json(PhoneTakeSetting(take: .idleOnly)))
        XCTAssertEqual(take, ["take": .string("idle_only")])
    }
}
