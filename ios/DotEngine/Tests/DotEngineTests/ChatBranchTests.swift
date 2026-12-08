import Foundation
import XCTest

@testable import DotEngine

/// New chat from here (item 2864): the call reaches the daemon's route with its key and decodes the chat it made; which
/// answers offer it and how its key is kept follow the web's rules (`branchrules.js`); and a chat that came from an answer
/// says where from in the view the phone reads (`branched_from`).
final class ChatBranchTests: XCTestCase {
    private static let host: String = "branch.test"

    override func setUp() {
        super.setUp()
        ActivityDaemon.reset()
    }

    private func api() -> DaemonAPI {
        let configuration: URLSessionConfiguration = URLSessionConfiguration.ephemeral
        configuration.protocolClasses = [ActivityDaemon.self]
        let session: URLSession = URLSession(configuration: configuration)
        return DaemonAPI(host: DaemonHost(name: Self.host, origin: URL(string: "https://\(Self.host)")!), key: "k", session: session, streamSession: session)
    }

    private static let made: String = """
        {"thread_id":"thr_new","run_id":"run_copy","title":"Plan the trip","source_thread_id":"thr_src","source_run_id":"run_b",
         "runs":2,"created":true}
        """

    private func runRecord(_ id: String = "run_b", status: String = "done", parent: String? = nil) -> RunRecord {
        RunRecord(
            id: id, threadId: "thr_src", goal: "g", mode: "task", model: "m", status: status, createdAt: 1, finishedAt: 2, result: "r",
            parentRunId: parent, source: "ui", effort: nil, inputTokens: nil, outputTokens: nil, approvals: nil, followsReaction: nil)
    }

    private func thread(lane: String? = nil) -> ThreadRecord {
        ThreadRecord(id: "thr_src", title: "Trip", source: "ui", createdAt: 1, updatedAt: 1, agentId: nil, laneOf: lane)
    }

    func testTheCallPostsTheAnswersRunAndItsKeyAndDecodesTheChatItMade() async throws {
        ActivityDaemon.answer("POST /api/threads/thr_src/branch", 201, Self.made)
        let chat: BranchedChat = try await api().branch(thread: "thr_src", run: "run_b", key: "3f2a9c1e-7b64-4d0a-9a55-0c1d2e3f4a5b")
        XCTAssertEqual(chat.threadId, "thr_new")
        XCTAssertEqual(chat.runId, "run_copy", "the copy of the answer, which a chat is opened by")
        XCTAssertEqual([chat.sourceThreadId, chat.sourceRunId, chat.title], ["thr_src", "run_b", "Plan the trip"])
        XCTAssertEqual(chat.runs, 2)
        XCTAssertTrue(chat.created)
        let sent: ActivityDaemon.Seen = try XCTUnwrap(ActivityDaemon.seen.last)
        XCTAssertEqual(sent.line, "POST /api/threads/thr_src/branch")
        let body: [String: String] = try JSONDecoder().decode([String: String].self, from: XCTUnwrap(sent.body))
        XCTAssertEqual(body, ["run_id": "run_b", "key": "3f2a9c1e-7b64-4d0a-9a55-0c1d2e3f4a5b"])
    }

    func testTheSameKeyAnswersTheChatItMadeAndARefusalIsTheDaemonsOwn() async throws {
        ActivityDaemon.answer("POST /api/threads/thr_src/branch", 200, Self.made.replacingOccurrences(of: "\"created\":true", with: "\"created\":false"))
        let again: BranchedChat = try await api().branch(thread: "thr_src", run: "run_b", key: "k")
        XCTAssertFalse(again.created, "a call sent again after a lost answer finds its chat, makes no second")
        XCTAssertEqual(again.threadId, "thr_new")
        ActivityDaemon.answer("POST /api/threads/thr_src/branch", 409, #"{"detail":"the answer is still being written"}"#)
        do {
            _ = try await api().branch(thread: "thr_src", run: "run_b", key: "k2")
            XCTFail("a refusal throws")
        } catch DaemonRequestError.status(let path, let code, _) {
            XCTAssertEqual([path, String(code)], ["/api/threads/thr_src/branch", "409"])
        }
    }

    func testOnlyAFinishedAnswerOfTheChatsOwnOffersANewChat() {
        XCTAssertTrue(canStartChat(from: runRecord(), in: thread()))
        XCTAssertFalse(canStartChat(from: runRecord(status: "running"), in: thread()), "an answer still being written")
        XCTAssertFalse(canStartChat(from: runRecord(status: "failed"), in: thread()))
        XCTAssertFalse(canStartChat(from: runRecord(status: "stopped"), in: thread()))
        XCTAssertFalse(canStartChat(from: runRecord(parent: "run_a"), in: thread()), "a helper's answer")
        XCTAssertFalse(canStartChat(from: runRecord(), in: thread(lane: "thr_main")), "a task of a chat")
        XCTAssertEqual(runOfFinalAnswer("r:run_b"), "run_b")
        XCTAssertNil(runOfFinalAnswer("a:12"), "an answer inside a run's work")
        XCTAssertNil(runOfFinalAnswer("w:run_b"), "an answer being written")
        XCTAssertNil(runOfFinalAnswer("u:run_b"))
    }

    func testAKeyIsKeptForAnAnswerUntilItsCallWentThrough() {
        var keys: BranchKeys = BranchKeys()
        let first: String = keys.key(for: "run_b")
        XCTAssertEqual(keys.key(for: "run_b"), first, "a tap sent again after a failure is the same call")
        XCTAssertNotEqual(keys.key(for: "run_c"), first, "another answer is another call")
        keys.done("run_b")
        XCTAssertNotEqual(keys.key(for: "run_b"), first, "once it went through, a later tap is a new chat")
    }

    func testAChatThatCameFromAnAnswerSaysWhereFromAndAnyOtherSaysNothing() throws {
        let plain: ThreadView = ThreadView(
            revision: 3, thread: thread(), summary: nil, runs: [runRecord()], older: false, newest: nil, newestEvents: [], newestEventsCut: false,
            queue: QueueView(held: false, messages: [], besideRunId: nil, besideThreadId: nil), asks: [], helpers: [], background: [],
            reactions: [], drafts: [])
        XCTAssertNil(plain.branchedFrom)
        XCTAssertNil(try JSONDecoder().decode(ThreadView.self, from: JSONEncoder().encode(plain)).branchedFrom, "a daemon before it sends none")
        var branched: ThreadView = plain
        branched.branchedFrom = try JSONDecoder().decode(BranchOrigin.self, from: Data(#"{"thread_id":"thr_src","title":"Trip","run_id":"run_b"}"#.utf8))
        let decoded: ThreadView = try JSONDecoder().decode(ThreadView.self, from: JSONEncoder().encode(branched))
        XCTAssertEqual(decoded.branchedFrom, BranchOrigin(threadId: "thr_src", title: "Trip", runId: "run_b"))
        XCTAssertEqual(branched.with(helpers: []).branchedFrom?.threadId, "thr_src", "a helper's step on the stream keeps it")
        XCTAssertEqual(branched.with(asks: []).branchedFrom?.runId, "run_b", "so does an ask that ended")
    }
}
