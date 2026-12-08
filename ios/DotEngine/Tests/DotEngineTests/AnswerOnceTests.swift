import XCTest

@testable import DotEngine

/// The owner's chat of 2026-12-08: a run said its report as a step's text and called finish with the same words, and
/// the chat showed both. The report stands once, as the answer, whatever the spacing and marks of the step's text and
/// the goal check's note under the result.
final class AnswerOnceTests: XCTestCase {
    private let report: String = "Yaklaşık 14,6 GB daha Çöp'e taşıdım: tarayıcı önbellekleri ve eski yükleyiciler."

    private func answers(said: String, result: String, restated: [Int]?) -> [String] {
        var chat: ChatProjection = ChatProjection(threadId: "thr_1")
        let run: RunRecord = RunRecord(
            id: "run_a", threadId: "thr_1", goal: "Clean the Mac up", mode: "task", model: "m", status: "done", createdAt: 1, finishedAt: 4,
            result: result, parentRunId: nil, source: "ui", effort: nil, inputTokens: nil, outputTokens: nil, approvals: nil, followsReaction: nil)
        chat.view = ThreadView(
            revision: 1, thread: ThreadRecord(id: "thr_1", title: "Chat", source: "ui", createdAt: 1, updatedAt: 1, agentId: nil),
            summary: nil, runs: [run], older: false, newest: nil, newestEvents: [], newestEventsCut: false,
            queue: QueueView(held: false, messages: [], besideRunId: nil, besideThreadId: nil), asks: [], helpers: [], background: [],
            reactions: [], drafts: [])
        var end: [String: JSONValue] = ["status": .string("done"), "result": .string(result), "needs": .string("")]
        if let restated { end["restated"] = .array(restated.map { .int($0) }) }
        var timeline: RunTimeline = RunTimeline()
        for event in [
            EventRecord(id: 1, runId: "run_a", ts: 2, kind: "assistant", data: ["text": .string(said), "step": .int(5), "tool_calls": .array([])]),
            EventRecord(id: 2, runId: "run_a", ts: 3, kind: "assistant", data: ["text": .string(""), "step": .int(6), "tool_calls": .array([.string("finish")])]),
            EventRecord(id: 3, runId: "run_a", ts: 4, kind: "run_finished", data: end),
        ] {
            timeline = timeline.adding(event) ?? timeline
        }
        chat.runs["run_a"] = timeline
        chat.freshness = .live
        let items: [TranscriptItem] = transcript(of: chat, pending: [], mode: .showAll, streaming: true, context: .none)
        return answerTexts(items)
    }

    /// The answers' words in the order the chat shows them, a step's text folded into the run's work included: a step's
    /// words that stay stand in the fold above the answer, not beside it.
    private func answerTexts(_ items: [TranscriptItem]) -> [String] {
        items.flatMap { item -> [String] in
            switch item {
            case .answer(_, let text, _, _): [text]
            case .work(let fold): answerTexts(fold.items)
            default: []
            }
        }
    }

    func testAStepsTextThatIsTheAnswerWithTheGoalChecksNoteUnderItStandsOnce() {
        let marked: String = "\(report)\n\n---\nGoal check: achieved; the run asked the owner about the rest, which is reasonable."
        XCTAssertEqual(answers(said: report, result: marked, restated: nil), [report])
        XCTAssertEqual(answers(said: "**\(report)**\n", result: marked, restated: nil), [report])
    }

    func testAStepsTextTheRunsEndNamesAsRestatedStandsOnce() {
        let longer: String = "\(report)\n\nThe rest stays where it is."
        XCTAssertEqual(answers(said: report, result: longer, restated: [5]), [longer])
    }

    func testAStepsTextThatSaysMoreThanTheAnswerStays() {
        let said: String = "\(report) Ama Çöp boşaltılamadı."
        XCTAssertEqual(answers(said: said, result: report, restated: nil), [said, report])
    }
}
