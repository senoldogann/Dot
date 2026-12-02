import XCTest

@testable import DotEngine

/// The pictures a run made stand in one strip under its answer once it ended (item 2432, the owner's report of
/// 2026-12-02): those `generate_image` gave back, its helpers' too, in the order they were made, each once; never a
/// picture the run only read, nor a screenshot.
final class MadeImagesTests: XCTestCase {
    private func event(_ id: Int, run: String, _ kind: String, _ data: [String: JSONValue]) -> EventRecord {
        EventRecord(id: id, runId: run, ts: Double(id), kind: kind, data: data)
    }

    private func result(_ id: Int, run: String, tool: String, ok: Bool, images: [String]) -> EventRecord {
        event(id, run: run, "tool_result", ["call_id": .string("c\(id)"), "tool": .string(tool), "ok": .bool(ok), "images": .array(images.map(JSONValue.string))])
    }

    private func finished(_ id: Int, run: String) -> EventRecord {
        event(id, run: run, "run_finished", ["status": .string("done"), "result": .string("Three cards are ready.")])
    }

    /// A run that made two cards, read one of them back, took a screenshot, failed one picture and made the first again.
    private var made: [EventRecord] {
        [
            result(10, run: "run_a", tool: "generate_image", ok: true, images: ["a.png"]),
            result(11, run: "run_a", tool: "read_file", ok: true, images: ["a.png", "read.png"]),
            result(12, run: "run_a", tool: "browser_screenshot", ok: true, images: ["shot.png"]),
            result(13, run: "run_a", tool: "generate_image", ok: false, images: ["broken.png"]),
            result(14, run: "run_a", tool: "generate_image", ok: true, images: ["b.png"]),
            result(15, run: "run_a", tool: "generate_image", ok: true, images: ["a.png"]),
        ]
    }

    func testOnlyThePicturesTheRunMadeInTheOrderTheyWereMadeEachOnceOnceItEnded() {
        XCTAssertEqual(madeImages(of: "run_a", events: made), [], "none while the run works")
        XCTAssertEqual(madeImages(of: "run_a", events: made + [finished(20, run: "run_a")]), ["a.png", "b.png"])
        XCTAssertEqual(madeImages(of: "run_a", events: made + [finished(20, run: "run_h")]), [], "a helper's end is not the run's")
    }

    func testAHelpersPicturesStandAmongTheRunsInTheOrderTheyWereMade() {
        let events: [EventRecord] = [
            result(10, run: "run_a", tool: "generate_image", ok: true, images: ["a.png"]),
            result(14, run: "run_a", tool: "generate_image", ok: true, images: ["b.png"]),
            // The helper's events come after the run's, as the chat holds each run's own: made between the two.
            result(12, run: "run_h", tool: "generate_image", ok: true, images: ["h.png"]),
            finished(13, run: "run_h"),
            finished(20, run: "run_a"),
        ]
        XCTAssertEqual(madeImages(of: "run_a", events: events), ["a.png", "h.png", "b.png"])
    }

    // MARK: The strip in the transcript

    private func chat(status: String, own: [EventRecord], helper: [EventRecord]) -> ChatProjection {
        var chat: ChatProjection = ChatProjection(threadId: "thr_1")
        let run: RunRecord = RunRecord(
            id: "run_a", threadId: "thr_1", goal: "Make three cards", mode: "chat", model: "m", status: status, createdAt: 1, finishedAt: nil,
            result: "Three cards are ready.", parentRunId: nil, source: "ui", effort: nil, inputTokens: nil, outputTokens: nil, approvals: nil,
            followsReaction: nil)
        let helped: HelperView = HelperView(
            runId: "run_h", parentRunId: "run_a", threadId: "thr_h", agentId: nil, title: "Card", status: "done", startedAt: 11, finishedAt: 13,
            provider: "dot", model: "m", effort: nil, step: nil, blocking: true, stop: "/api/runs/run_h/cancel")
        chat.view = ThreadView(
            revision: 1, thread: ThreadRecord(id: "thr_1", title: "Chat", source: "ui", createdAt: 1, updatedAt: 1, agentId: nil),
            summary: nil, runs: [run], older: false, newest: nil, newestEvents: [], newestEventsCut: false,
            queue: QueueView(held: false, messages: [], besideRunId: nil, besideThreadId: nil), asks: [], helpers: [helped], background: [],
            reactions: [], drafts: [], shownEvents: nil)
        for event in own + helper {
            chat.runs[event.runId] = (chat.runs[event.runId] ?? RunTimeline()).adding(event) ?? chat.runs[event.runId]
        }
        chat.freshness = .live
        return chat
    }

    private var calls: [EventRecord] {
        [
            event(9, run: "run_a", "tool_call", ["call_id": .string("c10"), "tool": .string("generate_image"), "args": .object([:])]),
            result(10, run: "run_a", tool: "generate_image", ok: true, images: ["a.png"]),
        ]
    }

    private var helperMade: [EventRecord] {
        [result(12, run: "run_h", tool: "generate_image", ok: true, images: ["h.png"]), finished(13, run: "run_h")]
    }

    func testTheStripStandsUnderTheFinalAnswerOnceTheRunEndedInEveryWayOfShowingTheWork() {
        let ended: ChatProjection = chat(status: "done", own: calls + [finished(20, run: "run_a")], helper: helperMade)
        for mode in ToolCallMode.allCases {
            let items: [TranscriptItem] = transcript(of: ended, pending: [], mode: mode, streaming: true, context: .none)
            let answer: Int? = items.firstIndex { $0.id == "r:run_a" }
            XCTAssertNotNil(answer, "\(mode)")
            XCTAssertEqual(answer.flatMap { $0 + 1 < items.count ? items[$0 + 1].id : nil }, "img:run_a", "\(mode): right under the answer")
            XCTAssertEqual(items.filter { $0.id == "img:run_a" }.map { item in
                if case .images(_, let names) = item { names } else { [] }
            }, [["a.png", "h.png"]], "\(mode)")
        }
        let talked: [TranscriptItem] = conversation(of: ended, pending: [], streaming: true, context: .none)
        XCTAssertEqual(talked.map(\.id), ["u:run_a", "r:run_a", "img:run_a"], "Show steps off keeps the pictures")
    }

    func testNoStripWhileTheRunWorksNorForARunThatMadeNoPicture() {
        let working: ChatProjection = chat(status: "running", own: calls, helper: helperMade)
        XCTAssertFalse(transcript(of: working, pending: [], mode: .showAll, streaming: true, context: .none).contains { $0.id == "img:run_a" })
        let plain: ChatProjection = chat(status: "done", own: [finished(20, run: "run_a")], helper: [])
        XCTAssertFalse(transcript(of: plain, pending: [], mode: .showAll, streaming: true, context: .none).contains { $0.id == "img:run_a" })
    }
}
