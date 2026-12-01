import XCTest

@testable import DotEngine

// sha256(b"QUJD").hexdigest(), as the daemon computes it.
private let keyDigestOfQUJD: String = "d9cae0dbdbf078b2020e2abe5fcd74bc1edba83c35f6b8a86d638ed9b8d3d1f9"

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
        let answer: [String: JSONValue] = try JSONDecoder().decode(
            [String: JSONValue].self, from: DaemonAPI.json(PhoneLeaseAnswer(allow: true, signature: "c2ln")))
        XCTAssertEqual(answer, ["allow": .bool(true), "signature": .string("c2ln")])
        let take: [String: JSONValue] = try JSONDecoder().decode(
            [String: JSONValue].self, from: DaemonAPI.json(PhoneTakeSetting(take: .idleOnly, at: 1_800_000_000, signature: "c2ln")))
        XCTAssertEqual(take, ["take": .string("idle_only"), "at": .int(1_800_000_000), "signature": .string("c2ln")])
        XCTAssertEqual(handoverMessage(ask: "a1"), Data("dot-handover:a1".utf8))
        XCTAssertEqual(takeMessage(rule: "ask", at: 5), Data("dot-take:ask:5".utf8))
        // The daemon's key_message: the SHA-256 of the key's base64, hex (sha256("QUJD") below).
        XCTAssertEqual(
            keyMessage(phone: "0123456789ab", publicKey: "QUJD"),
            Data("dot-payment-key:0123456789ab:\(keyDigestOfQUJD)".utf8))
    }
}

/// Item 2339: a payment's proof and the payment keys as the daemon reads and writes them.
final class PaymentProofTests: XCTestCase {
    func testAPhonesProofIsWrittenAsTheDaemonReadsIt() throws {
        let body: [String: JSONValue] = try JSONDecoder().decode(
            [String: JSONValue].self, from: DaemonAPI.json(ProvenDecisionBody(approve: true, note: "", proof: PaymentProofBody(phone: "ph_1", signature: "c2ln"))))
        guard case .object(let proof)? = body["proof"] else { return XCTFail("no proof") }
        XCTAssertEqual(Set(proof.keys), ["kind", "key_id", "signature", "client_data", "authenticator_data"])
        XCTAssertEqual(proof["kind"], .string("phone"))
        XCTAssertEqual(paymentMessage(approval: "apr_1"), Data("dot-payment:apr_1".utf8))
        XCTAssertEqual(passkeyMessage(passkey: "pk_1"), Data("dot-passkey:pk_1".utf8))
        XCTAssertEqual(phoneId(ofKey: "phone.0123456789ab.\(String(repeating: "x", count: 43))"), "0123456789ab")
        XCTAssertNil(phoneId(ofKey: "a-mac-token"))
    }

    func testThePaymentKeysReadAsTheDaemonWritesThem() throws {
        let view: PaymentKeysView = try JSONDecoder().decode(
            PaymentKeysView.self,
            from: Data(#"{"phones":["ph_1"],"pending":[{"phone_id":"ph_2","public_key":"k2","added_at":2.0}],"passkeys":[{"id":"pk_1","credential_id":"c","public_key":"k","rp_id":"mac.ts.net","origin":"https://mac.ts.net","label":"Mac","created_at":1.0,"confirmed_by":null}],"sent":null}"#.utf8))
        XCTAssertEqual(view.pending.first?.phoneId, "ph_2")
        XCTAssertEqual(view.phones, ["ph_1"])
        XCTAssertNil(view.passkeys.first?.confirmedBy)
    }
}
