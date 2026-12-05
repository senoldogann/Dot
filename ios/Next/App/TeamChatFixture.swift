#if DEBUG
    import DotEngine
    import Foundation

    /// The owner's busiest chat at its size (the Engineering team's chat measured on 2026-12-04: 45 runs and 55 helpers,
    /// 148 messages, 10,249 events on the chat's runs and 8,859 on its helpers'), the fixture of the open and typing
    /// checks (`-DotNextScene n2-team`, `UITests/ChatUITests+Open.swift`). The view holds the 20 newest runs and says older
    /// ones are left, as the daemon's does; the picture holds every run's and every helper's events, as a phone that
    /// watched the chat work keeps them. Built as values, not JSON: the events alone are about 19 MB of the contract's text.
    enum TeamChat {
        static let thread: String = "thr_fixture"
        /// The chat's runs, oldest first.
        static let runs: Int = 45
        static let helpers: Int = 55
        /// The newest runs the view holds (`Supervisor.tail`).
        static let window: Int = 20

        static func chat(now: Double) -> ChatProjection {
            ChatProjection.drawn(view: view(now: now), events: events(now: now), freshness: .live)
        }

        static func start(of run: Int, now: Double) -> Double { now - Double(runs - run) * 1800 }

        /// The helpers' parents: the runs with a delegate step, two or three helpers each.
        static func parent(of helper: Int) -> Int { (helper * 7) % runs }

        static func status(of run: Int) -> String {
            if run == runs - 1 { return "done" }
            switch run % 8 {
            case 1, 4, 6: return "failed"
            case 3 where run % 16 == 3: return "cancelled"
            default: return "done"
            }
        }

        /// How many steps run `run` took: 55 on average, from 12 to 237, so its events run from about 50 to 950.
        static func steps(of run: Int) -> Int {
            [12, 30, 45, 60, 237, 20, 55, 40, 70, 18, 52, 35][run % 12]
        }

        static func view(now: Double) -> ThreadView {
            let shown: [Int] = Array((runs - window)..<runs)
            let records: String = shown.map { run in
                let start: Double = start(of: run, now: now)
                return #"{"id":"run_t\#(run)","thread_id":"\#(thread)","goal":\#(quoted(goal(run))),"mode":"task","model":"claude_code:opus","status":"\#(status(of: run))","created_at":\#(start),"finished_at":\#(start + 1500),"result":"","parent_run_id":null,"source":"phone","effort":"high","input_tokens":148210,"output_tokens":9120,"approvals":"auto"}"#
            }.joined(separator: ",")
            let listed: String = (0..<helpers).reversed().prefix(50).map { helper in
                let begun: Double = start(of: parent(of: helper), now: now) + 200 + Double(helper % 3) * 10
                return #"{"run_id":"run_th\#(helper)","parent_run_id":"run_t\#(parent(of: helper))","thread_id":"thr_th\#(helper % 20)","agent_id":"agt_team\#(helper % 4)","title":"Measure the voice model's latency on part \#(helper)","status":"done","started_at":\#(begun),"finished_at":\#(begun + 900),"provider":"claude_code","model":"sonnet","effort":"medium","step":null,"blocking":true,"stop":"/api/runs/run_th\#(helper)/cancel"}"#
            }.joined(separator: ",")
            let json: String = """
                {"revision":412,
                 "thread":{"id":"\(thread)","title":"Voice model design","source":"phone","created_at":\(now - 90000),"updated_at":\(now),"agent_id":null},
                 "summary":null,"runs":[\(records)],
                 "older":true,"newest":null,"newest_events":[],"newest_events_cut":false,
                 "queue":{"held":false,"messages":[],"beside_run_id":null,"beside_thread_id":null},
                 "asks":[],"helpers":[\(listed)],
                 "background":[],"reactions":[],"drafts":[]}
                """
            do {
                return try JSONDecoder().decode(ThreadView.self, from: Data(json.utf8))
            } catch {
                preconditionFailure("the team chat's view does not decode: \(error)")
            }
        }

        static func events(now: Double) -> [EventRecord] {
            var events: [EventRecord] = []
            var id: Int = 1
            func add(_ run: String, _ ts: Double, _ kind: String, _ data: [String: JSONValue]) {
                events.append(EventRecord(id: id, runId: run, ts: ts, kind: kind, data: data))
                id += 1
            }
            func work(_ run: String, start: Double, steps: Int, seed: Int) {
                for step in 1...steps {
                    let at: Double = start + Double(step) * 20
                    add(run, at, "model_call", ["purpose": .string("step"), "model": .string("claude_code:opus"), "seconds": .double(4.2), "input_tokens": .int(48_000 + step)])
                    let words: String = step % 7 == 0 ? saying(seed + step) : ""
                    add(run, at + 4, "assistant", ["step": .int(step), "text": .string(words), "thinking": .string(thinking(seed + step)), "tool_calls": .int(1)])
                    let call: String = "c\(seed)_\(step)"
                    let (tool, args): (String, [String: JSONValue]) = toolCall(seed + step)
                    add(run, at + 5, "tool_call", ["call_id": .string(call), "tool": .string(tool), "args": .object(args)])
                    add(run, at + 9, "tool_result", ["call_id": .string(call), "tool": .string(tool), "ok": .bool((seed + step) % 13 != 0), "text": .string(output(seed + step))])
                }
            }
            for run in 0..<runs {
                let name: String = "run_t\(run)"
                let start: Double = start(of: run, now: now)
                add(name, start, "run_queued", ["goal": .string(goal(run)), "mode": .string("task"), "model": .string("claude_code:opus"), "parent_run_id": .null])
                add(name, start + 1, "run_started", [:])
                add(name, start + 2, "first_words", ["text": .string("Looking at the voice model's latency first."), "model": .string("haiku")])
                let steps: Int = steps(of: run)
                work(name, start: start + 3, steps: steps / 2, seed: run * 1000)
                if run % 2 == 0 {
                    // The owner's message into the working run, then the delegate step that starts its helpers.
                    add(name, start + 3 + Double(steps / 2) * 20 + 1, "steer", ["text": .string(steer(run))])
                }
                let delegated: [Int] = (0..<helpers).filter { parent(of: $0) == run }
                for helper in delegated {
                    let call: String = "d\(run)_\(helper)"
                    let at: Double = start + 190 + Double(helper % 3) * 10
                    add(name, at, "tool_call", ["call_id": .string(call), "tool": .string("delegate"), "args": .object(["goal": .string("Measure the voice model's latency on part \(helper)")])])
                    add(name, at + 1, "tool_result", ["call_id": .string(call), "tool": .string("delegate"), "ok": .bool(true), "text": .string("started run_th\(helper)")])
                }
                work(name, start: start + 3 + Double(steps / 2) * 20 + 5, steps: steps - steps / 2, seed: run * 1000 + 500)
                let status: String = status(of: run)
                add(name, start + 1500, "run_finished", ["status": .string(status), "result": .string(status == "done" ? answer(run) : "The build of the voice model failed: the audio test timed out after 120 s.")])
            }
            for helper in 0..<helpers {
                let name: String = "run_th\(helper)"
                let parent: Int = parent(of: helper)
                let start: Double = start(of: parent, now: now) + 200 + Double(helper % 3) * 10
                add(name, start, "run_queued", ["goal": .string("Measure the voice model's latency on part \(helper)"), "mode": .string("task"), "parent_run_id": .string("run_t\(parent)"), "agent_id": .string("agt_team\(helper % 4)")])
                add(name, start + 1, "run_started", [:])
                work(name, start: start + 2, steps: 40, seed: 100_000 + helper * 100)
                add(name, start + 900, "run_finished", ["status": .string("done"), "result": .string("Part \(helper): the first audio comes after **340 ms** on the Mac, 410 ms on the phone; the encoder takes 120 ms of it.")])
            }
            return events
        }

        private static func quoted(_ text: String) -> String {
            String(decoding: (try? JSONEncoder().encode(text)) ?? Data("\"\"".utf8), as: UTF8.self)
        }

        private static func goal(_ run: Int) -> String {
            [
                "Design the voice model's pipeline: speech in, the answer spoken back in under a second. Measure each part on the Mac and on the phone.",
                "Why does the first audio take 1.4 s? Split the time between the encoder, the model and the speaker.",
                "Try the smaller encoder and compare the word error rate on the 40 recordings.",
            ][run % 3]
        }

        private static func steer(_ run: Int) -> String {
            "Keep the Turkish recordings in the comparison too, and say which part of the time is the network (run \(run))."
        }

        private static func saying(_ seed: Int) -> String {
            "The encoder is the slow part on the phone; measuring it again with the audio cut to 16 kHz (\(seed))."
        }

        private static func thinking(_ seed: Int) -> String {
            String(repeating: "The latency adds up from the encoder, the model's first token and the speaker's buffer; the buffer is fixed at 120 ms. ", count: 5) + "(\(seed))"
        }

        private static func toolCall(_ seed: Int) -> (String, [String: JSONValue]) {
            switch seed % 6 {
            case 0, 1, 2:
                return ("shell", ["command": .string("cd ~/Projects/voice && uv run pytest tests/test_latency.py -q -k part\(seed % 40)")])
            case 3:
                return ("edit_file", ["path": .string("~/Projects/voice/src/voice/encoder.py"), "old": .string("rate = 48_000"), "new": .string("rate = 16_000")])
            case 4:
                return ("read_file", ["path": .string("~/Projects/voice/src/voice/pipeline\(seed % 9).py")])
            default:
                return ("write_file", ["path": .string("~/Projects/voice/notes/run\(seed).md"), "content": .string(String(repeating: "A measured line of the notes. ", count: 30))])
            }
        }

        /// A command's output of about 2.5 KB, the chat's average.
        private static func output(_ seed: Int) -> String {
            (1...36).map { "tests/test_latency.py::test_part\(seed % 40)_\($0) PASSED  [\($0 * 2)%] took \(Double(($0 * 37 + seed) % 900) / 10) ms" }.joined(separator: "\n")
        }

        /// A markdown answer of about 1.4 KB, one of 4 KB every seventh run and one of 12 KB, the chat's longest.
        private static func answer(_ run: Int) -> String {
            let rows: Int = run == runs - 3 ? 140 : run % 7 == 0 ? 40 : 8
            let table: String = (1...rows).map { "| part \($0) | \(($0 * 37 + run) % 900) ms | \(($0 * 11) % 300) ms | \($0 % 2 == 0 ? "phone" : "Mac") |" }.joined(separator: "\n")
            return [
                "## Run \(run): where the second goes",
                "The first audio comes after **\(900 + run * 7) ms**; the encoder takes `\(120 + run) ms` of it and the model's first token the rest. See [the notes](https://example.com/voice/\(run)).",
                "- The encoder at 16 kHz cuts 80 ms\n- The model's first token waits on the prompt cache\n- The speaker's buffer is fixed at 120 ms",
                "| Part | Mac | Phone | Where |\n|---|---|---|---|\n" + table,
                "```python\nrate = 16_000\nencoder = Encoder(rate=rate, chunk_ms=20)\nawait pipeline.run(encoder, model, speaker)\n```",
                "> The slow part was never the model: it was the order of the parts.",
            ].joined(separator: "\n\n")
        }
    }
#endif
