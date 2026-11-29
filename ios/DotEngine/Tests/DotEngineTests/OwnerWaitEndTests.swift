import XCTest

@testable import DotEngine

/// Item 2130, the owner's test of 2026-11-28: a run that waits on the owner ended with its decisions as text, the goal
/// check's raw note under them and Retry. Its answer is its words alone, the note is the run inspector's, and its end
/// card offers nothing: its question card carries the work on.
final class OwnerWaitEndTests: XCTestCase {
    private let marked: String =
        "The site is ready to publish.\n\n---\nGoal check: the goal waits on the owner, who is asked above, not on the run. Two choices are open."

    func testTheAnswerIsItsWordsAndTheNoteIsTheInspectors() {
        XCTAssertEqual(answerWords(marked), "The site is ready to publish.")
        XCTAssertEqual(goalCheckNote(marked), "the goal waits on the owner, who is asked above, not on the run. Two choices are open.")
        XCTAssertEqual(answerWords("No note here."), "No note here.")
        XCTAssertNil(goalCheckNote("No note here."))
    }

    func testAWaitingEndOffersNeitherRetryNorContinue() {
        let offer: EndOffer = EndOffer(resume: true, retry: true, cutOff: nil)
        XCTAssertEqual(endOffer(offer, status: waitingEnd), EndOffer(resume: false, retry: false, cutOff: nil))
        XCTAssertEqual(endOffer(offer, status: "failed"), offer)
    }

    func testTheTranscriptShowsTheAnswerWithoutTheNoteAndEndsWaiting() {
        var chat: ChatProjection = ChatProjection(threadId: "thr_1")
        let run: RunRecord = RunRecord(
            id: "run_a", threadId: "thr_1", goal: "Publish the site", mode: "task", model: "m", status: "done", createdAt: 1, finishedAt: 3,
            result: marked, parentRunId: nil, source: "ui", effort: nil, inputTokens: nil, outputTokens: nil, approvals: nil, followsReaction: nil)
        chat.view = ThreadView(
            revision: 1, thread: ThreadRecord(id: "thr_1", title: "Chat", source: "ui", createdAt: 1, updatedAt: 1, agentId: nil),
            summary: nil, runs: [run], older: false, newest: nil, newestEvents: [], newestEventsCut: false,
            queue: QueueView(held: false, messages: [], besideRunId: nil, besideThreadId: nil), asks: [], helpers: [], background: [],
            reactions: [], drafts: [])
        let finished: EventRecord = EventRecord(
            id: 2, runId: "run_a", ts: 2, kind: "run_finished",
            data: ["status": .string("done"), "result": .string(marked), "needs": .string(""), "waiting": .bool(true)])
        chat.runs["run_a"] = RunTimeline().adding(finished)
        chat.freshness = .live
        for items in [
            conversation(of: chat, pending: [], streaming: true, context: .none),
            transcript(of: chat, pending: [], mode: .showAll, streaming: true, context: .none),
        ] {
            let answers: [String] = items.compactMap { if case .answer(_, let text, _, _) = $0 { text } else { nil } }
            XCTAssertEqual(answers, ["The site is ready to publish."])
            XCTAssertTrue(items.contains { if case .ended(_, waitingEnd, _) = $0 { true } else { false } }, "it ends Waiting for you")
        }
    }
}
