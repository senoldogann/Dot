import AVFoundation
import DotEngine
import Foundation
import Observation
import os

/// Talk to Dot in a chat (item 2739; the web's `talk.js`, item 2652): a spoken conversation through the Mac's voice
/// (Cadence's Gemini Live), over `/api/voice/live` with the phone's own key. The composer's Talk button asks the Mac
/// whether Talk can start and says why not in the web's words; then it asks for the chat's ticket, opens the socket,
/// sends the ticket and its hello, and while the session lasts the microphone goes to the Mac as 16 kHz samples and the
/// voice comes back as 24 kHz samples, played on the speaker. What Dot heard and what it says show in the bar that takes
/// the composer's place, with the voice's state and End.
///
/// The audio session is a voice chat's (`.playAndRecord`, `.voiceChat`: the system's echo cancellation keeps the voice
/// out of the microphone), on the speaker unless a headset is in. A call or Siri (an interruption), the app leaving the
/// screen, or the audio system's reset ends the session with a line that says so; a microphone plugged in or out is
/// taken up again. What the phone saw of its own audio goes to the Mac at the start and at the end
/// (`POST /api/voice/report`), as the web page's does.
@MainActor
@Observable
final class TalkSession {
    enum Phase: Equatable {
        case idle
        case starting
        case live
    }

    private(set) var phase: Phase = .idle
    /// The voice's state, `listening`, `thinking` or `speaking`; empty before the first.
    private(set) var state: String = ""
    /// What Dot heard the owner say, and what it says, each the newest line.
    private(set) var heard: String = ""
    private(set) var said: String = ""
    /// Why Talk could not start or why it ended, said over the composer until tapped.
    private(set) var notice: String?

    @ObservationIgnored private var api: DaemonAPI?
    @ObservationIgnored private var socket: URLSessionWebSocketTask?
    @ObservationIgnored private var audio: TalkAudio?
    @ObservationIgnored private var receiving: Task<Void, Never>?
    @ObservationIgnored private var reporting: Task<Void, Never>?
    @ObservationIgnored private var holding: Task<Void, Never>?
    @ObservationIgnored private var observers: [NSObjectProtocol] = []
    /// Counts starts and ends: an await that comes back to an older go lets go of what it got.
    @ObservationIgnored private var go: Int = 0
    @ObservationIgnored private var speechId: Int = 0
    /// Whether the Mac decides when the owner takes the floor (it says `resume`), else Google does.
    @ObservationIgnored private var ownTurns: Bool = false
    @ObservationIgnored private var held: Bool = false
    @ObservationIgnored private var endedByMac: Bool = false
    @ObservationIgnored private let logger: Logger = Logger(subsystem: "dev.dotagent.phone.next", category: "talk")

    var isOn: Bool { phase != .idle }

    /// The Talk button: starts a session in `thread`, or ends the one that is on.
    func toggle(thread: String, api: DaemonAPI?) {
        if isOn {
            end(why: .stopped, notice: nil)
            return
        }
        notice = nil
        guard let api else {
            notice = String(localized: "Dot is not paired with a Mac.", comment: "Talk: the button was pressed with no paired Mac")
            return
        }
        go += 1
        let mine: Int = go
        self.api = api
        phase = .starting
        Task { await begin(thread: thread, api: api, mine: mine) }
    }

    /// End.
    func stop() {
        end(why: .stopped, notice: nil)
    }

    /// The app left the screen: the session ends, a task it started goes on.
    func leftTheScreen() {
        guard isOn else { return }
        end(why: .stopped, notice: String(localized: "Talk ended when Dot left the screen. A task at work goes on; its answer will be in the chat.", comment: "Talk: the session ended as the app went to the background"))
    }

    func clearNotice() { notice = nil }

    // MARK: Starting

    private func begin(thread: String, api: DaemonAPI, mine: Int) async {
        let ready: TalkReadiness
        do {
            ready = try await api.talkReadiness()
        } catch {
            refused(error, mine: mine)
            return
        }
        guard go == mine else { return }
        if let refusal = ready.refusal {
            fail(Self.words(refusal), mine: mine)
            return
        }
        if AVAudioApplication.shared.recordPermission == .undetermined {
            _ = await AVAudioApplication.requestRecordPermission()
        }
        guard go == mine else { return }
        guard AVAudioApplication.shared.recordPermission == .granted else {
            fail(DictationGate.microphoneDenied.failureWords ?? "", mine: mine)
            return
        }
        let audio: TalkAudio
        do {
            try Self.openSession()
            audio = try TalkAudio()
        } catch {
            logger.error("talk could not open the audio error=\(String(describing: error), privacy: .public)")
            fail(Self.failed(String(describing: error)), mine: mine)
            return
        }
        guard go == mine else {
            audio.close()
            return
        }
        self.audio = audio
        let ticket: TalkTicket
        do {
            ticket = try await api.openTalk(thread: thread)
        } catch {
            refused(error, mine: mine)
            return
        }
        guard go == mine else { return }
        guard let socket = api.talkSocket() else {
            fail(Self.failed("no address for the voice"), mine: mine)
            return
        }
        self.socket = socket
        socket.resume()
        do {
            try await socket.send(.string(ticket.ticket))
            try await socket.send(.string(talkHello))
        } catch {
            logger.error("talk socket did not open error=\(String(describing: error), privacy: .public)")
            fail(Self.failed(String(localized: "the voice on your Mac did not answer", comment: "Talk: the argument of 'could not start' when the socket failed")), mine: mine)
            return
        }
        guard go == mine else { return }
        receiving = Task { await receive(socket, mine: mine) }
        audio.capture { @Sendable data in socket.send(.data(data)) { _ in } }
        observe()
        reporting = Task { await reportPlayback(mine: mine) }
        phase = .live
        report(.started, why: .none)
        logger.info("talk started")
    }

    /// The session: a voice chat's, on the speaker unless a headset is in, Bluetooth headsets allowed.
    private static func openSession() throws {
        let session: AVAudioSession = AVAudioSession.sharedInstance()
        try session.setCategory(.playAndRecord, mode: .voiceChat, options: [.defaultToSpeaker, .allowBluetoothHFP])
        try session.setActive(true, options: .notifyOthersOnDeactivation)
    }

    // MARK: The Mac's frames

    private func receive(_ socket: URLSessionWebSocketTask, mine: Int) async {
        while go == mine {
            let message: URLSessionWebSocketTask.Message
            do {
                message = try await socket.receive()
            } catch {
                guard go == mine else { return }
                logger.info("talk socket closed code=\(socket.closeCode.rawValue, privacy: .public)")
                closedByMac()
                return
            }
            guard go == mine else { return }
            switch message {
            case .data(let pcm): audio?.play(pcm)
            case .string(let text): if let read = readTalkMessage(text) { take(read) }
            @unknown default: break
            }
        }
    }

    private func take(_ message: TalkMessage) {
        switch message {
        case .state("ended"):
            // The Mac ended the session and said why in its last caption (a refusal of Google's, a long silence).
            endedByMac = true
        case .state(let name): state = name
        case .caption(.user, let text, _): heard = text
        case .caption(.agent, let text, _): said = text
        case .speech(true, let id): speechId = id
        case .stop:
            holding?.cancel()
            held = false
            audio?.flush()
        case .resume: resumeVoice()
        case .gate(let open): gate(open: open)
        case .turns(let own): ownTurns = own
        case .hello, .speech, .other: break
        }
    }

    /// The Mac's speech gate heard the owner start talking over the voice: the voice pauses (nothing dropped) until the
    /// Mac says `stop` or `resume`, or after a quiet while (0.7 s when Google decides, 2.5 s when the Mac does).
    private func gate(open: Bool) {
        guard open, let audio, audio.isBusy else { return }
        if !held {
            held = true
            audio.pause()
        }
        holding?.cancel()
        let wait: Duration = ownTurns ? .milliseconds(2500) : .milliseconds(700)
        holding = Task { [weak self] in
            try? await Task.sleep(for: wait)
            guard !Task.isCancelled else { return }
            self?.resumeVoice()
        }
    }

    private func resumeVoice() {
        holding?.cancel()
        guard held else { return }
        held = false
        audio?.resume()
    }

    /// How much of the voice played, every 100 ms, as the web page tells it.
    private func reportPlayback(mine: Int) async {
        while go == mine, !Task.isCancelled {
            try? await Task.sleep(for: .milliseconds(100))
            guard go == mine, let audio, let socket else { return }
            let now: TalkPlayback = audio.playback()
            let played: TalkPlayed = TalkPlayed(id: speechId, ms: now.playedMs, queuedMs: now.queuedMs, busy: now.queuedMs > 0 && !held)
            socket.send(.string(talkPlayedMessage(played))) { _ in }
        }
    }

    private func closedByMac() {
        let why: String = said
        if endedByMac {
            end(why: .ended, notice: why.isEmpty ? Self.closedWords : why)
        } else {
            end(why: .closed, notice: Self.closedWords)
        }
    }

    // MARK: Interruptions

    private func observe() {
        let center: NotificationCenter = NotificationCenter.default
        observers = [
            center.addObserver(forName: AVAudioSession.interruptionNotification, object: nil, queue: .main) { [weak self] note in
                let began: Bool = (note.userInfo?[AVAudioSessionInterruptionTypeKey] as? UInt).flatMap(AVAudioSession.InterruptionType.init(rawValue:)) == .began
                guard began else { return }
                Task { @MainActor in
                    self?.end(why: .stopped, notice: String(localized: "Talk ended: something else took the microphone (a call, Siri). A task at work goes on; its answer will be in the chat.", comment: "Talk: an interruption ended the session"))
                }
            },
            center.addObserver(forName: .AVAudioEngineConfigurationChange, object: nil, queue: .main) { [weak self] _ in
                Task { @MainActor in self?.microphoneChanged() }
            },
            center.addObserver(forName: AVAudioSession.mediaServicesWereResetNotification, object: nil, queue: .main) { [weak self] _ in
                Task { @MainActor in self?.end(why: .failed, notice: Self.closedWords) }
            },
        ]
    }

    /// A headset plugged in or out: the engine stopped itself; it starts again on the new route.
    private func microphoneChanged() {
        guard phase == .live, let audio else { return }
        do {
            try audio.restart()
            logger.info("talk moved to another route")
        } catch {
            logger.error("talk lost the audio route error=\(String(describing: error), privacy: .public)")
            end(why: .failed, notice: Self.closedWords)
        }
    }

    // MARK: Ending

    private func refused(_ error: DaemonRequestError, mine: Int) {
        guard go == mine else { return }
        logger.error("talk refused error=\(error.description, privacy: .public)")
        if let refusal = error.talkRefusal {
            fail(Self.words(refusal), mine: mine)
        } else {
            fail(Self.failed(error.detail.isEmpty ? error.description : error.detail), mine: mine)
        }
    }

    private func fail(_ words: String, mine: Int) {
        guard go == mine else { return }
        end(why: .failed, notice: words)
    }

    /// Ends the session at any time, also while it starts; `notice` is said over the composer.
    private func end(why: TalkAudioReport.End, notice: String?) {
        let wasLive: Bool = phase == .live
        if wasLive { report(.ended, why: why) }
        go += 1
        receiving?.cancel()
        reporting?.cancel()
        holding?.cancel()
        receiving = nil
        reporting = nil
        holding = nil
        for observer in observers { NotificationCenter.default.removeObserver(observer) }
        observers = []
        socket?.cancel(with: .normalClosure, reason: nil)
        socket = nil
        audio?.close()
        audio = nil
        try? AVAudioSession.sharedInstance().setActive(false, options: .notifyOthersOnDeactivation)
        phase = .idle
        state = ""
        heard = ""
        said = ""
        speechId = 0
        ownTurns = false
        held = false
        endedByMac = false
        self.notice = notice
    }

    /// What the phone saw of its own audio, told to the Mac, which logs it; a failure to tell is of no matter.
    private func report(_ phase: TalkAudioReport.Phase, why: TalkAudioReport.End) {
        guard let api else { return }
        let seen: TalkPlayback = audio?.playback() ?? TalkPlayback(playedMs: 0, queuedMs: 0, loudest: 0, running: false, sampleRate: 0, heardMicrophone: false)
        let report: TalkAudioReport = TalkAudioReport(
            phase: phase, audioContext: audio == nil ? .none : seen.running ? .running : .suspended, sampleRate: Int(seen.sampleRate),
            microphone: seen.heardMicrophone ? .live : .none, played: seen.loudest > 0.001, level: Double(seen.loudest), why: why)
        let logger: Logger = logger
        Task {
            do {
                try await api.reportTalk(report)
            } catch {
                logger.info("talk report not taken error=\(String(describing: error), privacy: .public)")
            }
        }
    }

    // MARK: Words

    /// Why Talk cannot start, in the web's words (`talk.*` of `en-app.js`).
    static func words(_ refusal: TalkRefusal) -> String {
        switch refusal {
        case .off: String(localized: "Talk to Dot is off. Switch it on in Settings › General › Voice: while it is on, what the microphone hears goes to Google.", comment: "Talk: the owner's switch is off")
        case .unavailable: String(localized: "Talk to Dot needs a Mac with Apple silicon: its voice does not run on this Mac.", comment: "Talk: the Mac cannot run the voice")
        case .missingKey: String(localized: "Talk to Dot needs your Google AI Studio key. Add it in Settings › Providers › Google.", comment: "Talk: no Google key on the Mac")
        case .unsafeEnvironment: String(localized: "Dot's daemon is started with CADENCE_SMART_TURN set, a voice model Dot cannot check. Remove it and restart Dot.", comment: "Talk: the daemon's environment names an unchecked voice model")
        case .talking: String(localized: "You are already talking to Dot in another chat. End that first.", comment: "Talk: a session is open in another chat")
        }
    }

    static func failed(_ problem: String) -> String {
        String(localized: "Talk to Dot could not start: \(problem)", comment: "Talk: the session could not start; the argument is why")
    }

    static var closedWords: String {
        String(localized: "The voice connection closed. A task at work goes on; its answer will be in the chat.", comment: "Talk: the session's connection closed")
    }
}

/// What the player and the microphone did so far.
struct TalkPlayback: Sendable {
    let playedMs: Int
    let queuedMs: Int
    let loudest: Float
    let running: Bool
    let sampleRate: Double
    let heardMicrophone: Bool
}

/// The session's audio: one engine with the system's voice processing on its input (echo cancellation), a player of
/// the voice's 24 kHz samples, and a tap that turns the microphone into 16 kHz samples. The tap and the player's
/// completions run on the audio threads; what they share is under a lock.
final class TalkAudio: @unchecked Sendable {
    private let engine: AVAudioEngine = AVAudioEngine()
    private let player: AVAudioPlayerNode = AVAudioPlayerNode()
    private let voice: AVAudioFormat
    private let lock: NSLock = NSLock()
    private var send: (@Sendable (Data) -> Void)?
    private var queued: Int = 0
    private var played: Int = 0
    private var loudest: Float = 0
    private var heardMicrophone: Bool = false
    /// Bumped by a flush: a completion of a buffer scheduled before it counts for nothing.
    private var generation: Int = 0

    init() throws {
        guard let voice = AVAudioFormat(commonFormat: .pcmFormatFloat32, sampleRate: talkSpeakerRate, channels: 1, interleaved: false) else {
            throw TalkAudioError.noFormat
        }
        self.voice = voice
        try engine.inputNode.setVoiceProcessingEnabled(true)
        engine.attach(player)
        engine.connect(player, to: engine.mainMixerNode, format: voice)
        engine.prepare()
        try engine.start()
        player.play()
    }

    var isBusy: Bool { lock.withLock { queued > 0 } }

    /// Starts sending the microphone through `send`, in about 100 ms frames.
    func capture(_ send: @escaping @Sendable (Data) -> Void) {
        lock.withLock { self.send = send }
        installTap()
    }

    private func installTap() {
        let input: AVAudioInputNode = engine.inputNode
        let format: AVAudioFormat = input.outputFormat(forBus: 0)
        guard format.sampleRate > 0, format.channelCount > 0,
            let target = AVAudioFormat(commonFormat: .pcmFormatInt16, sampleRate: talkMicRate, channels: 1, interleaved: true),
            let converter = AVAudioConverter(from: format, to: target)
        else { return }
        let frames: AVAudioFrameCount = AVAudioFrameCount(format.sampleRate / 10)
        Self.install(on: input, size: frames, format: format) { [weak self] buffer in
            guard let self, let data = Self.convert(buffer, with: converter, to: target) else { return }
            let send: (@Sendable (Data) -> Void)? = self.lock.withLock {
                self.heardMicrophone = true
                return self.send
            }
            send?(data)
        }
    }

    private static func install(on input: AVAudioInputNode, size: AVAudioFrameCount, format: AVAudioFormat, take: @escaping @Sendable (AVAudioPCMBuffer) -> Void) {
        input.installTap(onBus: 0, bufferSize: size, format: format) { buffer, _ in take(buffer) }
    }

    private static func convert(_ buffer: AVAudioPCMBuffer, with converter: AVAudioConverter, to target: AVAudioFormat) -> Data? {
        let capacity: AVAudioFrameCount = AVAudioFrameCount(Double(buffer.frameLength) * target.sampleRate / buffer.format.sampleRate) + 16
        guard let out = AVAudioPCMBuffer(pcmFormat: target, frameCapacity: capacity) else { return nil }
        let given: GivenOnce = GivenOnce()
        var error: NSError?
        converter.convert(to: out, error: &error) { _, status in
            if given.done {
                status.pointee = .noDataNow
                return nil
            }
            given.done = true
            status.pointee = .haveData
            return buffer
        }
        guard error == nil, let samples = out.int16ChannelData?[0], out.frameLength > 0 else { return nil }
        return Data(bytes: samples, count: Int(out.frameLength) * 2)
    }

    /// Queues a frame of the voice.
    func play(_ pcm: Data) {
        let samples: [Float] = talkSamples(pcm)
        guard !samples.isEmpty, let buffer = AVAudioPCMBuffer(pcmFormat: voice, frameCapacity: AVAudioFrameCount(samples.count)),
            let channel = buffer.floatChannelData?[0]
        else { return }
        buffer.frameLength = AVAudioFrameCount(samples.count)
        samples.withUnsafeBufferPointer { source in channel.update(from: source.baseAddress!, count: samples.count) }
        let count: Int = samples.count
        let level: Float = talkLevel(samples)
        let scheduled: Int = lock.withLock {
            queued += count
            loudest = max(loudest, level)
            return generation
        }
        player.scheduleBuffer(buffer, completionCallbackType: .dataPlayedBack) { [weak self] _ in
            guard let self else { return }
            self.lock.withLock {
                guard self.generation == scheduled else { return }
                self.queued = max(0, self.queued - count)
                self.played += count
            }
        }
    }

    /// Drops everything queued: the owner spoke up.
    func flush() {
        lock.withLock {
            generation += 1
            queued = 0
        }
        player.stop()
        player.play()
    }

    func pause() { player.pause() }

    func resume() { player.play() }

    func playback() -> TalkPlayback {
        let running: Bool = engine.isRunning
        let rate: Double = engine.outputNode.outputFormat(forBus: 0).sampleRate
        return lock.withLock {
            TalkPlayback(
                playedMs: talkMilliseconds(samples: played, rate: talkSpeakerRate), queuedMs: talkMilliseconds(samples: queued, rate: talkSpeakerRate),
                loudest: loudest, running: running, sampleRate: rate, heardMicrophone: heardMicrophone)
        }
    }

    /// The route changed and the engine stopped itself: the tap goes on the new input and the engine starts again.
    func restart() throws {
        engine.inputNode.removeTap(onBus: 0)
        engine.stop()
        flush()
        engine.prepare()
        try engine.start()
        player.play()
        if lock.withLock({ send != nil }) { installTap() }
    }

    func close() {
        lock.withLock {
            send = nil
            generation += 1
            queued = 0
        }
        engine.inputNode.removeTap(onBus: 0)
        player.stop()
        engine.stop()
    }

    private final class GivenOnce: @unchecked Sendable { var done: Bool = false }

    enum TalkAudioError: Error { case noFormat }
}
