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
/// knows, and what its microphone gave (item 2743): the rate and channels the microphone's tap delivered, the frames
/// sent to the daemon so far, and the microphone's loudest frame (0 to 1).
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
    public let inputRate: Int
    public let inputChannels: Int
    public let framesSent: Int
    public let micLevel: Double

    public init(
        phase: Phase, audioContext: Audio, sampleRate: Int, microphone: Microphone, played: Bool, level: Double, why: End,
        inputRate: Int, inputChannels: Int, framesSent: Int, micLevel: Double
    ) {
        self.phase = phase
        self.audioContext = audioContext
        self.sampleRate = sampleRate
        self.microphone = microphone
        self.played = played
        self.level = min(1, max(0, level))
        self.why = why
        self.inputRate = inputRate
        self.inputChannels = inputChannels
        self.framesSent = framesSent
        self.micLevel = min(1, max(0, micLevel))
    }

    enum CodingKeys: String, CodingKey {
        case phase, microphone, played, level, why
        case audioContext = "audio_context"
        case sampleRate = "sample_rate"
        case inputRate = "input_rate"
        case inputChannels = "input_channels"
        case framesSent = "frames_sent"
        case micLevel = "mic_level"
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

/// The photo the owner showed Dot (item 2844, "Show Dot" on the call screen), named by the id the daemon's one upload
/// route gave it, as the daemon's `shown_attachment` reads it (`voice/talk_bridge.py`): a few dozen bytes, a text frame
/// like the hello, so the socket's frame limits are untouched. The photo itself never rides on the socket.
public func talkShowMessage(attachment: String) -> String {
    let encoder: JSONEncoder = JSONEncoder()
    encoder.outputFormatting = .sortedKeys
    guard let data: Data = try? encoder.encode(TalkShow(attachment: attachment)) else { preconditionFailure("a photo's name always encodes") }
    return String(decoding: data, as: UTF8.self)
}

private struct TalkShow: Encodable {
    let type: String = "show"
    let attachment: String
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

/// The microphone's samples at the tap's rate turned into the daemon's rate, one stretch at a time (item 2743): a box
/// filter, each output sample the mean of the input over its own span of `step` input samples, the span's fractional
/// ends weighed. Over a whole stream exactly one output sample comes per `step` input samples, whatever the sizes of the
/// stretches the tap delivers; the state carries the part of the next output sample already summed from one stretch to
/// the next. A rate below the target (a Bluetooth headset's 8 kHz) repeats samples.
public struct TalkResampler: Sendable, Equatable {
    /// Input samples per output sample.
    public let step: Double
    /// How much of the next output sample's span is summed, in input samples.
    public let filled: Double
    public let sum: Double

    public init(from rate: Double, to target: Double) {
        precondition(rate > 0 && target > 0, "a resampler needs two rates above zero")
        self.init(step: rate / target, filled: 0, sum: 0)
    }

    init(step: Double, filled: Double, sum: Double) {
        self.step = step
        self.filled = filled
        self.sum = sum
    }
}

/// A stretch resampled, and the resampler to take the next stretch with.
public struct TalkResampled: Sendable, Equatable {
    public let samples: [Float]
    public let resampler: TalkResampler
}

/// The samples of `input` at the daemon's rate, by `resampler` (see `TalkResampler`).
public func talkResample(_ input: [Float], with resampler: TalkResampler) -> TalkResampled {
    let step: Double = resampler.step
    var filled: Double = resampler.filled
    var sum: Double = resampler.sum
    var output: [Float] = []
    output.reserveCapacity(Int(Double(input.count) / step) + 2)
    for sample in input {
        var left: Double = 1
        while left > 1e-12 {
            let take: Double = min(left, step - filled)
            sum += Double(sample) * take
            filled += take
            left -= take
            if filled >= step - 1e-9 {
                output.append(Float(sum / step))
                sum = 0
                filled = 0
            }
        }
    }
    return TalkResampled(samples: output, resampler: TalkResampler(step: step, filled: filled, sum: sum))
}

/// The microphone's bytes as frames of at most `most` bytes (an even count), in order: the daemon takes no frame
/// larger than 16 KB, and a short frame reaches its speech gate sooner.
public func talkFrames(_ pcm: Data, most: Int) -> [Data] {
    precondition(most >= 2 && most % 2 == 0, "a frame holds whole 16-bit samples")
    return stride(from: 0, to: pcm.count, by: most).map { start in
        pcm.subdata(in: (pcm.startIndex + start)..<(pcm.startIndex + min(pcm.count, start + most)))
    }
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

/// The loudness of an RMS `rms` (0 to 1) on the call screen's ring (item 2744, the web's `ringLevel`): -55 dB and
/// quieter is 0, -5 dB and louder is 1.
public func talkRingLevel(_ rms: Float) -> Double {
    guard rms > 0 else { return 0 }
    return min(1, max(0, (20 * log10(Double(rms)) + 55) / 50))
}

/// The ring's level shown next, from the one shown and the one heard: it rises fast and falls slowly, as a meter does
/// (the web's `easedLevel`).
public func talkEasedLevel(shown: Double, heard: Double) -> Double {
    shown + (heard - shown) * (heard > shown ? 0.35 : 0.1)
}

/// What the call screen says Dot does (item 2744).
public enum TalkCallMood: Equatable, Sendable {
    case connecting
    case listening
    case thinking
    case speaking
}

/// The call screen's mood from the session: connecting until it is live, then the voice's state; a live session whose
/// voice has said no state yet listens, as the web's screen does.
public func talkCallMood(live: Bool, state: String) -> TalkCallMood {
    guard live else { return .connecting }
    switch state {
    case "thinking": return .thinking
    case "speaking": return .speaking
    default: return .listening
    }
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
    /// Whether the ticket is for a second socket of the call that is open in this chat, which a change of the voice or
    /// its speed opens before the first one closes (item 2767).
    let switching: Bool

    enum CodingKeys: String, CodingKey {
        case threadId = "thread_id"
        case switching = "switch"
    }
}

/// The address of the Talk socket on `origin`: `wss` for `https`, `ws` for the debug build's loopback daemon. `voice` is
/// the call screen's choice in the daemon's one value, `Kore:fast` (the voice's name, a colon, the speed's name; the
/// daemon's `talk_choice.py`); it rides in the address, where Cadence's page client puts it too (item 2767).
public func talkSocketURL(origin: URL, voice: String? = nil) -> URL? {
    guard var components: URLComponents = URLComponents(url: origin, resolvingAgainstBaseURL: false) else { return nil }
    components.scheme = components.scheme == "http" ? "ws" : "wss"
    components.path = "/api/voice/live"
    if let voice, !voice.isEmpty { components.queryItems = [URLQueryItem(name: "voice", value: voice)] }
    return components.url
}

extension DaemonAPI {
    public func talkReadiness() async throws(DaemonRequestError) -> TalkReadiness { try await get("/api/voice/talk", query: []) }

    /// A ticket for a session in the chat `thread`; refused with the reason in `talkRefusal`. With `switching`, the
    /// ticket is for a second socket of the call already open in `thread` (a change of voice or speed, item 2767).
    public func openTalk(thread: String, switching: Bool = false) async throws(DaemonRequestError) -> TalkTicket {
        try await send("POST", "/api/voice/sessions", body: Self.json(TalkOpenBody(threadId: thread, switching: switching)))
    }

    public func reportTalk(_ report: TalkAudioReport) async throws(DaemonRequestError) {
        try await sendVoid("POST", "/api/voice/report", body: Self.json(report))
    }

    /// The Talk socket, not resumed yet, with the phone's key on it (the guard lets a listed phone's key through on this
    /// path alone, with no `Origin`); `nil` when the daemon's address makes no socket address.
    public func talkSocket(voice: String? = nil) async throws(DaemonRequestError) -> URLSessionWebSocketTask? {
        try await proveDaemon()
        guard let url: URL = talkSocketURL(origin: host.origin, voice: voice) else { return nil }
        var request: URLRequest = URLRequest(url: url)
        request.setValue("Bearer \(key)", forHTTPHeaderField: "Authorization")
        request.timeoutInterval = 30
        return streamSession.webSocketTask(with: request)
    }
}
