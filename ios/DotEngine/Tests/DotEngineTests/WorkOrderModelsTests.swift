import XCTest

@testable import DotEngine

/// A work order that waits for the owner, as the daemon lists it, and the owner's answer (item 3047).
final class WorkOrderModelsTests: XCTestCase {
    func testAnEscalatedOrderDecodesAndTheAnswerEncodes() throws {
        let json = Data(
            """
            [{"order":{"id":"wo_1","title":"Pick a supplier","status":"escalated","note":"which one?",            "brief":"b","acceptance":"a","agent_id":"agent_1","attempts":1,"run_ids":[],"tainted":false,            "created_at":1,"updated_at":2},"agent_name":"Scout","objective_title":null}]
            """.utf8)
        let views = try JSONDecoder().decode([WorkOrderView].self, from: json)
        XCTAssertEqual(views.first?.order.status, "escalated")
        XCTAssertEqual(views.first?.agentName, "Scout")
        let body = try JSONEncoder().encode(WorkOrderAnswer(answer: "The cheaper one.", drop: false))
        XCTAssertEqual(
            try JSONSerialization.jsonObject(with: body) as? [String: AnyHashable],
            ["answer": "The cheaper one.", "drop": false])
    }
}
