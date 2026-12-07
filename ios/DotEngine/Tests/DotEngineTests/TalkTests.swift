import Foundation
import XCTest

@testable import DotEngine

/// Talk on the phone (item 2739): the frames of Cadence's protocol read and written as the daemon sends and reads them
/// (`cadence/local/protocol.py`), the sound converted both ways, and the daemon's refusal read from its error.
final class TalkTests: XCTestCase {
    func testTheDaemonsFramesAreRead() {
        XCTAssertEqual(readTalkMessage(#"{"type":"hello","mic_rate":16000,"speaker_rate":24000}"#), .hello)
        XCTAssertEqual(readTalkMessage(#"{"type":"state","state":"thinking"}"#), .state("thinking"))
        XCTAssertEqual(
            readTalkMessage(#"{"type":"caption","who":"user","text":"Klasörde ne var?","final":false}"#),
            .caption(who: .user, text: "Klasörde ne var?", final: false))
        XCTAssertEqual(readTalkMessage(#"{"type":"caption","who":"agent","text":"İki dosya."}"#), .caption(who: .agent, text: "İki dosya.", final: false))
        XCTAssertEqual(readTalkMessage(#"{"type":"speech","phase":"start","id":3}"#), .speech(start: true, id: 3))
        XCTAssertEqual(readTalkMessage(#"{"type":"speech","phase":"end","id":3}"#), .speech(start: false, id: 3))
        XCTAssertEqual(readTalkMessage(#"{"type":"stop"}"#), .stop)
        XCTAssertEqual(readTalkMessage(#"{"type":"resume"}"#), .resume)
        XCTAssertEqual(readTalkMessage(#"{"type":"gate","open":true}"#), .gate(open: true))
        XCTAssertEqual(readTalkMessage(#"{"type":"turns","own":false}"#), .turns(own: false))
        XCTAssertEqual(readTalkMessage(#"{"type":"acks","folder":"default"}"#), .other("acks"))
        XCTAssertEqual(readTalkMessage(#"{"type":"caption","who":"room","text":"x"}"#), .other("caption"))
        XCTAssertNil(readTalkMessage("not json"))
        XCTAssertNil(readTalkMessage(#"["type"]"#))
        XCTAssertNil(readTalkMessage(#"{"state":"listening"}"#))
    }

    func testThePhonesFramesAreWrittenAsCadenceReadsThem() throws {
        XCTAssertEqual(talkHello, #"{"type":"hello"}"#)
        let played: Data = Data(talkPlayedMessage(TalkPlayed(id: 2, ms: 1200, queuedMs: 300, busy: true)).utf8)
        let object: [String: Any] = try XCTUnwrap(try JSONSerialization.jsonObject(with: played) as? [String: Any])
        XCTAssertEqual(object["type"] as? String, "played")
        XCTAssertEqual(object["id"] as? Int, 2)
        XCTAssertEqual(object["ms"] as? Int, 1200)
        XCTAssertEqual(object["queuedMs"] as? Int, 300)
        XCTAssertEqual(object["busy"] as? Bool, true)
    }

    func testTheShownPhotoIsNamedAsTheDaemonReadsIt() throws {
        let message: String = talkShowMessage(attachment: "att_mxdr1w9q_3059bb")
        XCTAssertEqual(message, #"{"attachment":"att_mxdr1w9q_3059bb","type":"show"}"#)
        // A few dozen bytes: far under the socket's 16 KB frame limit, which the photo itself never rides on.
        XCTAssertLessThan(message.utf8.count, 100)
    }

    func testSoundIsSixteenBitLittleEndianBothWays() {
        let pcm: Data = talkPCM16([0, 1, -1, 0.5, 2, -2])
        XCTAssertEqual(pcm.count, 12)
        XCTAssertEqual(Array(pcm.prefix(4)), [0x00, 0x00, 0xFF, 0x7F], "0 then 32767, low byte first")
        XCTAssertEqual(Array(pcm[4..<6]), [0x01, 0x80], "-1 is -32767")
        XCTAssertEqual(Array(pcm[8..<12]), [0xFF, 0x7F, 0x01, 0x80], "outside -1...1 is clipped")
        let back: [Float] = talkSamples(pcm)
        XCTAssertEqual(back.count, 6)
        XCTAssertEqual(back[1], 1)
        XCTAssertEqual(back[3], 0.5, accuracy: 0.0001)
        XCTAssertEqual(talkSamples(Data([0x00, 0x40, 0x7F])), [Float(0x4000) / Float(Int16.max)], "an odd last byte is left out")
        XCTAssertEqual(talkLevel([]), 0)
        XCTAssertEqual(talkLevel([0.5, -0.5]), 0.5, accuracy: 0.0001)
        XCTAssertEqual(talkMilliseconds(samples: 2400, rate: talkSpeakerRate), 100)
    }

    func testTheReadinessTheReportAndTheRefusalReadAsTheDaemonSendsThem() throws {
        let ready: TalkReadiness = try JSONDecoder().decode(
            TalkReadiness.self, from: Data(#"{"live":true,"refusal":"missing_key","language":"tr","talking_in":null}"#.utf8))
        XCTAssertEqual(ready.refusal, .missingKey)
        XCTAssertNil(ready.talkingIn)
        let report: Data = DaemonAPI.json(
            TalkAudioReport(
                phase: .started, audioContext: .running, sampleRate: 48_000, microphone: .live, played: false, level: 3, why: .none,
                inputRate: 44_100, inputChannels: 1, framesSent: 12, micLevel: 0.25))
        let object: [String: Any] = try XCTUnwrap(try JSONSerialization.jsonObject(with: report) as? [String: Any])
        XCTAssertEqual(object["audio_context"] as? String, "running")
        XCTAssertEqual(object["input_rate"] as? Int, 44_100)
        XCTAssertEqual(object["input_channels"] as? Int, 1)
        XCTAssertEqual(object["frames_sent"] as? Int, 12)
        XCTAssertEqual(object["mic_level"] as? Double, 0.25)
        XCTAssertEqual(object["sample_rate"] as? Int, 48_000)
        XCTAssertEqual(object["level"] as? Double, 1, "the daemon takes 0 to 1")
        XCTAssertEqual(object["why"] as? String, "")
        let refused: DaemonRequestError = .status(
            path: "/api/voice/sessions", code: 422,
            body: #"{"message":"a Talk session is already open: end it first","context":{"code":"talking","chat":"t1"}}"#)
        XCTAssertEqual(refused.talkRefusal, .talking)
        XCTAssertNil(DaemonRequestError.status(path: "/api/voice/sessions", code: 404, body: #"{"message":"no chat","context":{}}"#).talkRefusal)
    }

    /// The microphone's stretches, whatever their sizes, come out at 16 kHz: one second at 44.1 kHz in the tap's uneven
    /// stretches gives 16,000 samples, and a 440 Hz tone stays 440 Hz (its zero crossings) at the same loudness.
    func testTheMicrophoneIsResampledTo16kHzAcrossStretchesOfAnySize() {
        let rate: Double = 44_100
        let tone: [Float] = (0..<Int(rate)).map { Float(0.5 * sin(2 * Double.pi * 440 * Double($0) / rate)) }
        var resampler: TalkResampler = TalkResampler(from: rate, to: talkMicRate)
        var out: [Float] = []
        var start: Int = 0
        for size in [4410, 4096, 1, 4800, 937].cycle(until: tone.count) {
            let end: Int = min(tone.count, start + size)
            let stretch: TalkResampled = talkResample(Array(tone[start..<end]), with: resampler)
            out += stretch.samples
            resampler = stretch.resampler
            start = end
            if start == tone.count { break }
        }
        XCTAssertEqual(out.count, 16_000, "exactly one output sample per 2.75625 input samples")
        let crossings: Int = zip(out, out.dropFirst()).filter { ($0 < 0) != ($1 < 0) }.count
        XCTAssertEqual(Double(crossings), 880, accuracy: 2, "a 440 Hz tone crosses zero 880 times a second")
        XCTAssertEqual(Double(talkLevel(out)), 0.5 / 2.0.squareRoot(), accuracy: 0.01, "the box filter keeps a voice's loudness")
        let whole: TalkResampled = talkResample(tone, with: TalkResampler(from: rate, to: talkMicRate))
        XCTAssertEqual(whole.samples.count, out.count, "one stretch or many, the same samples")
        for (one, many) in zip(whole.samples, out) { XCTAssertEqual(one, many, accuracy: 1e-5) }
    }

    func testA48kHzOr8kHzMicrophoneIsResampledToo() {
        let fast: TalkResampled = talkResample([Float](repeating: 0.25, count: 4800), with: TalkResampler(from: 48_000, to: talkMicRate))
        XCTAssertEqual(fast.samples.count, 1600)
        XCTAssertTrue(fast.samples.allSatisfy { abs($0 - 0.25) < 1e-6 })
        let slow: TalkResampled = talkResample([0.1, -0.2, 0.3], with: TalkResampler(from: 8_000, to: talkMicRate))
        XCTAssertEqual(slow.samples, [0.1, 0.1, -0.2, -0.2, 0.3, 0.3], "a headset's 8 kHz repeats each sample")
    }

    func testTheMicrophoneGoesInFramesTheDaemonTakes() {
        let pcm: Data = Data((0..<7000).map { UInt8($0 % 251) })
        let frames: [Data] = talkFrames(pcm, most: 3200)
        XCTAssertEqual(frames.map(\.count), [3200, 3200, 600])
        XCTAssertEqual(frames.reduce(Data(), +), pcm)
        XCTAssertEqual(talkFrames(Data(), most: 3200), [])
    }

    func testTheCallRingFollowsLoudnessInDecibels() {
        XCTAssertEqual(talkRingLevel(0), 0)
        XCTAssertEqual(talkRingLevel(-0.5), 0)
        XCTAssertEqual(talkRingLevel(0.0001), 0)  // -80 dB
        XCTAssertEqual(talkRingLevel(1), 1)
        XCTAssertEqual(talkRingLevel(0.01), 0.3, accuracy: 0.0001)  // -40 dB
        XCTAssertEqual(talkRingLevel(0.1), 0.7, accuracy: 0.0001)  // -20 dB
    }

    func testTheCallRingRisesFastAndFallsSlowly() {
        XCTAssertEqual(talkEasedLevel(shown: 0, heard: 1), 0.35, accuracy: 0.0001)
        XCTAssertEqual(talkEasedLevel(shown: 1, heard: 0), 0.9, accuracy: 0.0001)
        XCTAssertEqual(talkEasedLevel(shown: 0.5, heard: 0.5), 0.5)
    }

    func testTheCallScreenSaysConnectingUntilTheSessionIsLive() {
        XCTAssertEqual(talkCallMood(live: false, state: "speaking"), .connecting)
        XCTAssertEqual(talkCallMood(live: true, state: ""), .listening)
        XCTAssertEqual(talkCallMood(live: true, state: "listening"), .listening)
        XCTAssertEqual(talkCallMood(live: true, state: "thinking"), .thinking)
        XCTAssertEqual(talkCallMood(live: true, state: "speaking"), .speaking)
    }

    func testTheSocketIsOnTheDaemonsOwnOrigin() {
        XCTAssertEqual(talkSocketURL(origin: URL(string: "https://mac.tailnet.ts.net")!)?.absoluteString, "wss://mac.tailnet.ts.net/api/voice/live")
        XCTAssertEqual(talkSocketURL(origin: URL(string: "http://127.0.0.1:8420")!)?.absoluteString, "ws://127.0.0.1:8420/api/voice/live")
    }

    /// Item 2767: the call screen's voice and speed ride in the socket's address, in the one value the daemon reads.
    func testTheCallScreensVoiceAndSpeedRideInTheSocketsAddress() {
        let origin: URL = URL(string: "https://mac.tailnet.ts.net")!
        XCTAssertEqual(talkSocketURL(origin: origin, voice: "Kore:fast")?.absoluteString, "wss://mac.tailnet.ts.net/api/voice/live?voice=Kore:fast")
        XCTAssertEqual(talkSocketURL(origin: origin, voice: "Puck:veryfast")?.query, "voice=Puck:veryfast")
        XCTAssertEqual(talkSocketURL(origin: origin, voice: "")?.absoluteString, "wss://mac.tailnet.ts.net/api/voice/live", "no choice, no query")
        XCTAssertEqual(talkSocketURL(origin: origin, voice: nil)?.absoluteString, "wss://mac.tailnet.ts.net/api/voice/live")
    }
}

private extension Array where Element == Int {
    /// The sizes over and over, enough of them to add up past `total`.
    func cycle(until total: Int) -> [Int] {
        var sizes: [Int] = []
        var sum: Int = 0
        while sum < total {
            for size in self {
                sizes.append(size)
                sum += size
            }
        }
        return sizes
    }
}
