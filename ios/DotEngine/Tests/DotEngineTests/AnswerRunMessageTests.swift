import XCTest

@testable import DotEngine

/// Item 2888: the run an owner's answer to a question starts has the request it goes on with and the answer in its goal;
/// the chat shows the answer alone, as the request is the message of the run that asked, so it is not shown twice.
final class AnswerRunMessageTests: XCTestCase {
    private let request: String = "Boş yer aç: önbellekleri ve eski yükleyicileri Çöp'e taşı."

    func testTheAnswerAloneIsTheMessageOfTheRunItStarted() {
        XCTAssertEqual(messageWords("\(request)\n\n(Answer to a question of the run) Evet, ikisini de taşı"), "Evet, ikisini de taşı")
        XCTAssertEqual(
            messageWords("\(request)\n\n(Answer to a question of the run) Evet\n\n(Answer to a question of the run) Hayır"), "Hayır")
        XCTAssertEqual(messageWords(request), request)
    }

    func testTheTranscriptShowsTheAnswerAloneAsTheOwnersMessage() {
        var chat: ChatProjection = ChatProjection(threadId: "thr_1")
        let run: RunRecord = RunRecord(
            id: "run_b", threadId: "thr_1", goal: "\(request)\n\n(Answer to a question of the run) Evet, ikisini de taşı", mode: "task", model: "m",
            status: "done", createdAt: 1, finishedAt: 3, result: "Taşıdım.", parentRunId: nil, source: "ui", effort: nil, inputTokens: nil,
            outputTokens: nil, approvals: nil, followsReaction: nil)
        chat.view = ThreadView(
            revision: 1, thread: ThreadRecord(id: "thr_1", title: "Chat", source: "ui", createdAt: 1, updatedAt: 1, agentId: nil),
            summary: nil, runs: [run], older: false, newest: nil, newestEvents: [], newestEventsCut: false,
            queue: QueueView(held: false, messages: [], besideRunId: nil, besideThreadId: nil), asks: [], helpers: [], background: [],
            reactions: [], drafts: [])
        chat.freshness = .live
        let items: [TranscriptItem] = conversation(of: chat, pending: [], streaming: true, context: .none)
        let owners: [String] = items.compactMap { if case .owner(_, let text, _, _) = $0 { text } else { nil } }
        XCTAssertEqual(owners, ["Evet, ikisini de taşı"])
    }
}
