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
            TalkAudioReport(phase: .started, audioContext: .running, sampleRate: 48_000, microphone: .live, played: false, level: 3, why: .none))
        let object: [String: Any] = try XCTUnwrap(try JSONSerialization.jsonObject(with: report) as? [String: Any])
        XCTAssertEqual(object["audio_context"] as? String, "running")
        XCTAssertEqual(object["sample_rate"] as? Int, 48_000)
        XCTAssertEqual(object["level"] as? Double, 1, "the daemon takes 0 to 1")
        XCTAssertEqual(object["why"] as? String, "")
        let refused: DaemonRequestError = .status(
            path: "/api/voice/sessions", code: 422,
            body: #"{"message":"a Talk session is already open: end it first","context":{"code":"talking","chat":"t1"}}"#)
        XCTAssertEqual(refused.talkRefusal, .talking)
        XCTAssertNil(DaemonRequestError.status(path: "/api/voice/sessions", code: 404, body: #"{"message":"no chat","context":{}}"#).talkRefusal)
    }

    func testTheSocketIsOnTheDaemonsOwnOrigin() {
        XCTAssertEqual(talkSocketURL(origin: URL(string: "https://mac.tailnet.ts.net")!)?.absoluteString, "wss://mac.tailnet.ts.net/api/voice/live")
        XCTAssertEqual(talkSocketURL(origin: URL(string: "http://127.0.0.1:8420")!)?.absoluteString, "ws://127.0.0.1:8420/api/voice/live")
    }
}
