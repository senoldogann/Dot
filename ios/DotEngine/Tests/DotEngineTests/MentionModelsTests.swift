import XCTest

@testable import DotEngine

/// Your posts (item 2144): the daemon's JSON (`MentionsView`, `CheckResult`, as `model_dump_json` writes them) decodes,
/// and the settings the phone sends carry every key `MentionsRequest` requires.
final class MentionModelsTests: XCTestCase {
    static let view: String =
        #"{"settings":{"enabled":true,"x_handle":"o","linkedin_handle":"","trigger":"@Dot","minutes":5},"platforms":[{"platform":"x","handle":"o","primed":true,"looked_at":10.0,"next_look_at":310.0,"error":null,"error_at":null,"last":"3 posts read; 1 new with @Dot"},{"platform":"linkedin","handle":"","primed":false,"looked_at":null,"next_look_at":null,"error":null,"error_at":null,"last":""}],"picked":[{"platform":"x","post_id":"1","url":"https://x.com/o/status/1","text":"@Dot hi","at":10.0,"thread_id":"thr_1","run_id":"run_1","error":null}]}"#

    func testThePageAndACheckDecode() throws {
        let page: MentionsView = try JSONDecoder().decode(MentionsView.self, from: Data(Self.view.utf8))
        XCTAssertEqual(page.settings.xHandle, "o")
        XCTAssertEqual(page.platforms.map(\.id), ["x", "linkedin"])
        XCTAssertEqual(page.picked.first?.runId, "run_1")
        let check: MentionsCheck = try JSONDecoder().decode(
            MentionsCheck.self,
            from: Data(#"{"outcomes":[{"platform":"x","end":"looked","posts":3,"mentions":1,"posted":1,"error":null}],"view":\#(Self.view)}"#.utf8))
        XCTAssertEqual(check.outcomes.first?.posted, 1)
    }

    func testTheSettingsSentCarryEveryKey() throws {
        let body: Data = try JSONEncoder().encode(MentionSettings(enabled: false, xHandle: "o", linkedinHandle: "", trigger: "@Dot", minutes: 10))
        let object: [String: Any] = try XCTUnwrap(JSONSerialization.jsonObject(with: body) as? [String: Any])
        XCTAssertEqual(Set(object.keys), ["enabled", "x_handle", "linkedin_handle", "trigger", "minutes"])
    }
}
