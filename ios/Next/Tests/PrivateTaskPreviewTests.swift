import Foundation
import XCTest
@testable import DotNext

final class PrivateTaskPreviewTests: XCTestCase {
    let enrollment = PreviewEnrollment(phone: "000000000001", key: Data(0..<32))
    let route = "#/runs/run_demo"
    let sent = 1_700_000_000

    func testDaemonVectorsRenderTheImageFailedAndWaitingAlerts() throws {
        let cases: [(PrivateTaskOutcome, String)] = [
            (.image, "AAECAwQFBgcICQoLdaRQp7aP0eT83GwNtndWLEALUu0gaoojaIcebO3ybm7G91D8wrfEzqtEsc3yaaW5qag="),
            (.failed, "AAECAwQFBgcICQoLdaRQp7aP0eT83GwNtndWLEALUu0gaoojaIceY+H6ZW6AqMpTvsZRWKpAYClKsDPZwiYd"),
            (.waiting, "AAECAwQFBgcICQoLdaRQp7aP0eT83GwNtndWLEALUu0gaoojaIcecuH6fWKK7ZWhghgi94j4ts77/K/BIODZtw=="),
        ]
        for (outcome, box) in cases {
            let envelope = PrivatePreviewEnvelope(version: 1, issued: sent, box: box)
            let preview = try XCTUnwrap(envelope.opened(enrollment: enrollment, route: route, now: sent + 1))
            XCTAssertEqual(preview.bot, "Vesper")
            XCTAssertEqual(preview.outcome, outcome)
            XCTAssertFalse(preview.outcome.words.isEmpty)
        }
    }

    func testFailedKeyRemovalCannotClaimPrivatePreviewsAreOff() throws {
        let suite = "preview-opt-out-" + UUID().uuidString
        let defaults = try XCTUnwrap(UserDefaults(suiteName: suite))
        defer { defaults.removePersistentDomain(forName: suite) }
        PreviewKeyStore.changePreference(true, defaults: defaults)
        PreviewKeyStore.changePreference(false, defaults: defaults, revoke: { false })
        XCTAssertTrue(defaults.bool(forKey: PreviewKeyStore.setting))
        XCTAssertTrue(defaults.bool(forKey: PreviewKeyStore.revocationPending))
        PreviewKeyStore.changePreference(false, defaults: defaults, revoke: { true })
        XCTAssertFalse(defaults.bool(forKey: PreviewKeyStore.setting))
        XCTAssertFalse(defaults.bool(forKey: PreviewKeyStore.revocationPending))
    }

    func testWrongPhoneRouteTimeVersionAndCiphertextCannotReplaceTheGenericAlert() {
        let box = "AAECAwQFBgcICQoLdaRQp7aP0eT83GwNtndWLEALUu0gaoojaIcebO3ybm7G91D8wrfEzqtEsc3yaaW5qag="
        let envelope = PrivatePreviewEnvelope(version: 1, issued: sent, box: box)
        XCTAssertNil(envelope.opened(enrollment: enrollment, route: "#/runs/run_other", now: sent))
        XCTAssertNil(envelope.opened(enrollment: enrollment, route: route, now: sent + 300))
        let other = PreviewEnrollment(phone: "000000000002", key: enrollment.key)
        XCTAssertNil(envelope.opened(enrollment: other, route: route, now: sent))
        let newer = PrivatePreviewEnvelope(version: 2, issued: sent, box: box)
        XCTAssertNil(newer.opened(enrollment: enrollment, route: route, now: sent))
        let tampered = PrivatePreviewEnvelope(version: 1, issued: sent, box: "B" + String(box.dropFirst()))
        XCTAssertNil(tampered.opened(enrollment: enrollment, route: route, now: sent))
    }
}
