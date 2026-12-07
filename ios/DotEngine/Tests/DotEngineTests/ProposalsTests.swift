import Foundation
import XCTest

@testable import DotEngine

/// The plugin proposals Activity answers, as the daemon writes them (`ScoutView`).
final class ProposalsTests: XCTestCase {
    func testAPluginProposalReads() throws {
        let body: Data = Data(
            #"""
            {"proposals":[{"id":"pdf-tools","kind":"update","name":"PDF tools","publisher":"acme","tier":"b","source":"github",
              "category":"docs","repository":"acme/pdf","commit":"abc","homepage":"","skills":["split"],"licence":"MIT","stars":3,
              "pushed":"2026-11-01","risk":null,"refuse":false,"does":"Splits PDFs","why":"You read PDFs","needs":"",
              "fit":0.7,"findings":[],"previous":"abb","changed":[],"state":"proposed","found_at":1,"failure":null}],
             "refused":[],"last_run":null,"last_summary":"","running":false,"time":"03:00"}
            """#.utf8)
        let read: ScoutProposals = try JSONDecoder().decode(ScoutProposals.self, from: body)
        XCTAssertEqual(read.proposals.first?.key, "update:pdf-tools", "an update and a new plugin of one name are two proposals")
        XCTAssertNil(read.proposals.first?.risk, "no review yet")
    }
}
