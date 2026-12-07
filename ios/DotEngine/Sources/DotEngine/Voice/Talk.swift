import Foundation

// Talk to Dot on the phone (item 2739; the web's since item 2652, `routes_talk.py`, `talk_session.py`): a spoken
// conversation with Dot in a chat, through Cadence's Gemini Live on the Mac. The phone asks whether Talk can start
// (`GET /api/voice/talk`), asks for a one-use ticket for the chat (`POST /api/voice/sessions`), opens
// `/api/voice/live` with its own key and sends the ticket as the socket's first message, then `{"type":"hello"}`.
// Binary frames carry sound, text frames JSON (Cadence's `protocol.py`): the microphone goes as 16 kHz mono signed
// 16-bit little endian, the voice comes back as 24 kHz mono signed 16-bit little endian. What the phone saw of its own
// audio goes to `POST /api/voice/report` (item 2704), as the web page's does. Everything here is pure or a request;
// the audio itself is the app's.

/// The rate of the microphone's samples the daemon reads.
public let talkMicRate: Double = 16_000
/// The rate of the voice's samples the daemon sends.
public let talkSpeakerRate: Double = 24_000

/// Why Talk cannot start (`TalkError`'s `context.code`, `RefusalCode` on the daemon).
public enum TalkRefusal: String, Codable, Sendable, Hashable {
    case off
    case unavailable
    case missingKey = "missing_key"
    case unsafeEnvironment = "unsafe_environment"
    case talking
}

/// `GET /api/voice/talk`: whether the owner switched Talk on, why it cannot start when it cannot, the voice's language
/// and the chat a session is open in.
public struct TalkReadiness: Codable, Sendable, Hashable {
    public let live: Bool
    public let refusal: TalkRefusal?
    public let language: String
    public let talkingIn: String?

    public init(live: Bool, refusal: TalkRefusal?, language: String, talkingIn: String?) {
        self.live = live
        self.refusal = refusal
        self.language = language
        self.talkingIn = talkingIn
    }

    enum CodingKeys: String, CodingKey {
        case live, refusal, language
        case talkingIn = "talking_in"
    }
}

/// `POST /api/voice/sessions`: the one-use ticket the socket's first message carries, good for `seconds`.
public struct TalkTicket: Codable, Sendable, Hashable {
    public let ticket: String
    public let seconds: Double

    public init(ticket: String, seconds: Double) {
        self.ticket = ticket
        self.seconds = seconds
    }
}

/// What the phone saw of its own audio in a session (`TalkReport` on the daemon, item 2704), in the words the daemon
/// knows.
public struct TalkAudioReport: Encodable, Sendable, Hashable {
    public enum Phase: String, Encodable, Sendable { case started, ended }
    /// The state of the phone's audio engine, in the web's AudioContext words.
    public enum Audio: String, Encodable, Sendable { case none, suspended, running, closed, interrupted }
    public enum Microphone: String, Encodable, Sendable { case none, live, muted, ended }
    /// Why it ended: the owner's End, the socket closed, a start that failed, the daemon's own end; empty at the start.
    public enum End: String, Encodable, Sendable {
        case none = ""
        case stopped, closed, failed, ended
    }

    public let phase: Phase
    public let audioContext: Audio
    public let sampleRate: Int
    public let microphone: Microphone
    public let played: Bool
    public let level: Double
    public let why: End

    public init(phase: Phase, audioContext: Audio, sampleRate: Int, microphone: Microphone, played: Bool, level: Double, why: End) {
        self.phase = phase
        self.audioContext = audioContext
        self.sampleRate = sampleRate
        self.microphone = microphone
        self.played = played
        self.level = min(1, max(0, level))
        self.why = why
    }

    enum CodingKeys: String, CodingKey {
        case phase, microphone, played, level, why
        case audioContext = "audio_context"
        case sampleRate = "sample_rate"
    }
}

/// A text frame of the daemon's, read (Cadence's `protocol.py`); what the phone does not act on is `other`.
public enum TalkMessage: Equatable, Sendable {
    case hello
    /// `listening`, `thinking`, `speaking`, or `ended` when the daemon ended the session (its last caption says why).
    case state(String)
    case caption(who: TalkSpeaker, text: String, final: Bool)
    /// A stretch of the voice begins (`start`) or ends; its id is what the playback reports name.
    case speech(start: Bool, id: Int)
    /// Drop everything queued for playback at once: the owner spoke up.
    case stop
    /// The voice paused for a sound that was not a turn goes on.
    case resume
    /// The daemon's speech gate heard a person start (open) or stop talking.
    case gate(open: Bool)
    /// Whether the daemon decides when the owner takes the floor (and says `resume`), or Google does.
    case turns(own: Bool)
    case other(String)
}

public enum TalkSpeaker: String, Sendable {
    case user
    case agent
}

private struct TalkFrame: Decodable {
    let type: String
    let state: String?
    let who: String?
    let text: String?
    let final: Bool?
    let phase: String?
    let id: Int?
    let open: Bool?
    let own: Bool?
}

/// A text frame read, or `nil` when it is not a JSON object with a string `type`.
public func readTalkMessage(_ text: String) -> TalkMessage? {
    guard let data: Data = text.data(using: .utf8), let frame: TalkFrame = try? JSONDecoder().decode(TalkFrame.self, from: data)
    else { return nil }
    switch frame.type {
    case "hello": return .hello
    case "state": return frame.state.map(TalkMessage.state) ?? .other(frame.type)
    case "caption":
        guard let who: TalkSpeaker = frame.who.flatMap(TalkSpeaker.init(rawValue:)), let words: String = frame.text else { return .other(frame.type) }
        return .caption(who: who, text: words, final: frame.final ?? false)
    case "speech":
        guard let phase: String = frame.phase, let id: Int = frame.id else { return .other(frame.type) }
        return .speech(start: phase == "start", id: id)
    case "stop": return .stop
    case "resume": return .resume
    case "gate": return frame.open.map { TalkMessage.gate(open: $0) } ?? .other(frame.type)
    case "turns": return frame.own.map { TalkMessage.turns(own: $0) } ?? .other(frame.type)
    default: return .other(frame.type)
    }
}

/// The phone's hello, sent right after the ticket.
public let talkHello: String = #"{"type":"hello"}"#

/// How much of the voice the phone has played, sent every 100 ms (`note_played` on the daemon): the speech it plays,
/// what it played of it, what is still queued, and whether the voice still plays.
public struct TalkPlayed: Encodable, Sendable, Hashable {
    public let type: String = "played"
    public let id: Int
    public let ms: Int
    public let queuedMs: Int
    public let busy: Bool

    public init(id: Int, ms: Int, queuedMs: Int, busy: Bool) {
        self.id = id
        self.ms = ms
        self.queuedMs = queuedMs
        self.busy = busy
    }
}

/// The text frame of a playback report.
public func talkPlayedMessage(_ played: TalkPlayed) -> String {
    let encoder: JSONEncoder = JSONEncoder()
    encoder.outputFormatting = .sortedKeys
    guard let data: Data = try? encoder.encode(played) else { preconditionFailure("a playback report always encodes") }
    return String(decoding: data, as: UTF8.self)
}

/// Samples of -1...1 as signed 16-bit little endian; a sample outside the range is clipped.
public func talkPCM16(_ samples: [Float]) -> Data {
    var data: Data = Data(capacity: samples.count * 2)
    for sample in samples {
        let clipped: Float = min(1, max(-1, sample))
        let value: Int16 = Int16((clipped * Float(Int16.max)).rounded())
        withUnsafeBytes(of: value.littleEndian) { data.append(contentsOf: $0) }
    }
    return data
}

/// Signed 16-bit little endian samples as -1...1; an odd last byte is left out.
public func talkSamples(_ pcm: Data) -> [Float] {
    let count: Int = pcm.count / 2
    var samples: [Float] = []
    samples.reserveCapacity(count)
    pcm.withUnsafeBytes { (raw: UnsafeRawBufferPointer) in
        for index in 0..<count {
            let value: Int16 = Int16(littleEndian: raw.loadUnaligned(fromByteOffset: index * 2, as: Int16.self))
            samples.append(Float(value) / Float(Int16.max))
        }
    }
    return samples
}

/// The loudness of samples, 0 to 1 (their root mean square).
public func talkLevel(_ samples: [Float]) -> Float {
    guard !samples.isEmpty else { return 0 }
    let sum: Float = samples.reduce(0) { $0 + $1 * $1 }
    return min(1, (sum / Float(samples.count)).squareRoot())
}

/// The milliseconds `samples` play for at `rate`.
public func talkMilliseconds(samples: Int, rate: Double) -> Int {
    Int((Double(samples) * 1000 / rate).rounded())
}

private struct TalkErrorBody: Decodable {
    let context: TalkErrorContext?
}

private struct TalkErrorContext: Decodable {
    let code: TalkRefusal?
}

extension DaemonRequestError {
    /// Why the daemon refused a Talk session (`TalkError`'s `context.code`), or `nil` when it was another failure.
    public var talkRefusal: TalkRefusal? {
        guard case .status(_, _, let body) = self, let data: Data = body.data(using: .utf8),
            let answer: TalkErrorBody = try? JSONDecoder().decode(TalkErrorBody.self, from: data)
        else { return nil }
        return answer.context?.code
    }
}

private struct TalkOpenBody: Encodable {
    let threadId: String

    enum CodingKeys: String, CodingKey { case threadId = "thread_id" }
}

/// The address of the Talk socket on `origin`: `wss` for `https`, `ws` for the debug build's loopback daemon.
public func talkSocketURL(origin: URL) -> URL? {
    guard var components: URLComponents = URLComponents(url: origin, resolvingAgainstBaseURL: false) else { return nil }
    components.scheme = components.scheme == "http" ? "ws" : "wss"
    components.path = "/api/voice/live"
    return components.url
}

extension DaemonAPI {
    public func talkReadiness() async throws(DaemonRequestError) -> TalkReadiness { try await get("/api/voice/talk", query: []) }

    /// A ticket for a session in the chat `thread`; refused with the reason in `talkRefusal`.
    public func openTalk(thread: String) async throws(DaemonRequestError) -> TalkTicket {
        try await send("POST", "/api/voice/sessions", body: Self.json(TalkOpenBody(threadId: thread)))
    }

    public func reportTalk(_ report: TalkAudioReport) async throws(DaemonRequestError) {
        try await sendVoid("POST", "/api/voice/report", body: Self.json(report))
    }

    /// The Talk socket, not resumed yet, with the phone's key on it (the guard lets a listed phone's key through on this
    /// path alone, with no `Origin`); `nil` when the daemon's address makes no socket address.
    public func talkSocket() -> URLSessionWebSocketTask? {
        guard let url: URL = talkSocketURL(origin: host.origin) else { return nil }
        var request: URLRequest = URLRequest(url: url)
        request.setValue("Bearer \(key)", forHTTPHeaderField: "Authorization")
        request.timeoutInterval = 30
        return streamSession.webSocketTask(with: request)
    }
}
