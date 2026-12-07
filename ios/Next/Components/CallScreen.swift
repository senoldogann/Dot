import DotEngine
import SwiftUI

extension EnvironmentValues {
    /// The chat's Talk session (items 2739 and 2744), owned by the chat screen: the composer says over its pill why Talk
    /// could not start or why it ended; `nil` where there is no chat to talk in (the gallery).
    @Entry var talkSession: TalkSession? = nil
}

/// Who the call is with: the chat's bot (Dot in a plain chat), or a group chat's team.
struct CallPeer {
    let name: String
    let botId: String
    let look: AgentLook?
    /// A group chat's bots, whose faces stand in the bot's place; empty for a bot's chat.
    let team: [TeamMember]
}

/// The call screen (item 2744; the web's `.call-screen`): while Talk is on it covers the chat, as a phone call covers
/// the app it was started from. The bot's face stands large in rings that swell with the sound (the microphone's while
/// the owner talks, the voice's while it speaks) and breathe while it listens, an arc runs round it while it thinks;
/// over it the name, the voice's state and the call's clock; under it what Dot heard and what it says; at the foot Mute
/// and End. Under Reduce Motion nothing moves: the rings stand still and the state is said in words.
struct CallScreen: View {
    let talk: TalkSession
    let peer: CallPeer
    @Environment(\.accessibilityReduceMotion) private var reduceMotion: Bool
    @Environment(\.scenePhase) private var scenePhase: ScenePhase

    private var mood: TalkCallMood { talkCallMood(live: talk.phase == .live, state: talk.state) }

    var body: some View {
        VStack(spacing: Space.xl) {
            head
                .padding(.top, Space.xxl)
            Spacer(minLength: Space.m)
            CallStage(talk: talk, peer: peer, mood: mood, moving: !reduceMotion && scenePhase == .active)
                .frame(width: 260, height: 260)
            Spacer(minLength: Space.m)
            captions
            controls
                .padding(.bottom, Space.xl)
        }
        .padding(.horizontal, Space.gutter)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(Tone.ground.ignoresSafeArea())
        .sensoryFeedback(.impact(weight: .medium), trigger: talk.phase == .live)
        .accessibilityElement(children: .contain)
        .accessibilityAddTraits(.isModal)
        .accessibilityLabel(String(localized: "Call with \(peer.name)", comment: "VoiceOver: the call screen of a spoken conversation; the argument is the bot's name"))
        .accessibilityIdentifier("call.screen")
    }

    private var head: some View {
        VStack(spacing: Space.xxs) {
            Text(peer.name).textRole(.title).foregroundStyle(Tone.text).lineLimit(1)
                .accessibilityAddTraits(.isHeader)
            Text(moodWords).textRole(.body).foregroundStyle(Tone.secondary)
                .contentTransition(.opacity)
                .animation(motionAnimation(.message, reduceMotion: reduceMotion), value: mood)
                .accessibilityIdentifier("call.state")
            if let since = talk.liveSince {
                Text(since, style: .timer).textRole(.label).tabularNumbers().foregroundStyle(Tone.tertiary)
                    .accessibilityIdentifier("call.clock")
            }
        }
        .multilineTextAlignment(.center)
    }

    private var moodWords: String {
        switch mood {
        case .connecting: String(localized: "Connecting…", comment: "Settings: the link to the Mac is being opened")
        case .listening: String(localized: "Listening", comment: "Talk: the voice listens")
        case .thinking: String(localized: "Thinking", comment: "Capsule: the run's model is thinking")
        case .speaking: String(localized: "Speaking", comment: "Talk: the voice speaks")
        }
    }

    private var captions: some View {
        VStack(spacing: Space.xs) {
            if !talk.heard.isEmpty {
                Text(talk.heard).textRole(.body).foregroundStyle(Tone.secondary).lineLimit(2).truncationMode(.head)
                    .accessibilityIdentifier("call.heard")
            }
            if !talk.said.isEmpty {
                Text(talk.said).textRole(.headline).foregroundStyle(Tone.text).lineLimit(4).truncationMode(.head)
                    .accessibilityIdentifier("call.said")
            }
        }
        .multilineTextAlignment(.center)
        .frame(maxWidth: 440, minHeight: 96, alignment: .bottom)
        .animation(motionAnimation(.message, reduceMotion: reduceMotion), value: talk.heard)
        .animation(motionAnimation(.message, reduceMotion: reduceMotion), value: talk.said)
    }

    private var controls: some View {
        HStack(spacing: Space.xxl * 2) {
            CallButton(
                systemImage: talk.muted ? "mic.slash.fill" : "mic.fill",
                title: String(localized: "Mute", comment: "Call screen: the label under the button that mutes the microphone"),
                label: talk.muted
                    ? String(localized: "Turn the microphone on", comment: "VoiceOver: the call screen's Mute while the microphone is muted")
                    : String(localized: "Mute the microphone", comment: "VoiceOver: the call screen's Mute button"),
                fill: talk.muted ? Tone.text : Tone.nested, ink: talk.muted ? Tone.ground : Tone.text
            ) { talk.setMuted(!talk.muted) }
            .accessibilityAddTraits(talk.muted ? .isSelected : [])
            .accessibilityIdentifier("call.mute")
            CallButton(
                systemImage: "phone.down.fill",
                title: String(localized: "End", comment: "Talk: the button that ends the spoken conversation"),
                label: String(localized: "End the call", comment: "VoiceOver: the call screen's button that ends the spoken conversation"),
                fill: Tone.failure, ink: Tone.paper
            ) { talk.stop() }
            .accessibilityIdentifier("call.end")
        }
        .sensoryFeedback(.selection, trigger: talk.muted)
    }
}

/// A round button of the call screen with its word under it, as the phone's own call screen has.
private struct CallButton: View {
    let systemImage: String
    let title: String
    let label: String
    let fill: Color
    let ink: Color
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            VStack(spacing: Space.xs) {
                Image(systemName: systemImage)
                    .font(.system(.title2, weight: .semibold))
                    .foregroundStyle(ink)
                    .contentTransition(.symbolEffect(.replace))
                    .frame(width: 72, height: 72)
                    .background(fill, in: Circle())
                Text(title).textRole(.label).foregroundStyle(Tone.secondary)
            }
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .accessibilityLabel(label)
    }
}

/// The face in its rings, drawn each frame while it moves: the ring nearest the face follows the sound's level, eased as
/// a meter is; two rings breathe out from it while Dot listens or the call connects (slower); an arc runs round it
/// while Dot thinks.
private struct CallStage: View {
    let talk: TalkSession
    let peer: CallPeer
    let mood: TalkCallMood
    let moving: Bool
    @State private var meter: CallMeter = CallMeter()

    var body: some View {
        let tint: Color = peer.team.isEmpty ? botLook(id: peer.botId, look: peer.look).1.color : Tone.secondary
        TimelineView(.animation(paused: !moving)) { context in
            let time: Double = context.date.timeIntervalSinceReferenceDate
            let level: Double = moving ? meter.next(talk.ringLevel()) : 0
            ZStack {
                if mood == .listening || mood == .connecting {
                    let period: Double = mood == .connecting ? 2.4 : 1.8
                    ForEach(0..<2, id: \.self) { index in
                        let phase: Double = moving ? ((time / period) + Double(index) / 2).truncatingRemainder(dividingBy: 1) : 0.5
                        Circle()
                            .stroke(tint.opacity(0.35 * (1 - phase)), lineWidth: 2)
                            .scaleEffect(0.62 + 0.38 * phase)
                    }
                }
                Circle()
                    .fill(tint.opacity(0.14 + 0.22 * level))
                    .scaleEffect(0.6 + 0.22 * level)
                if mood == .thinking {
                    Circle()
                        .trim(from: 0, to: 0.22)
                        .stroke(tint.opacity(0.7), style: StrokeStyle(lineWidth: 3, lineCap: .round))
                        .scaleEffect(0.66)
                        .rotationEffect(.degrees(moving ? (time * 220).truncatingRemainder(dividingBy: 360) : 0))
                }
                face(alive: mood == .speaking)
            }
        }
        .accessibilityHidden(true)
    }

    @ViewBuilder private func face(alive: Bool) -> some View {
        if peer.team.isEmpty {
            LivingBotFace(id: peer.botId, look: peer.look, size: 132, alive: alive)
        } else {
            TeamFaces(members: peer.team, size: 96, most: 3)
        }
    }
}

/// The ring's shown level between frames: a reference, so a frame's easing does not draw the view again.
@MainActor
private final class CallMeter {
    private var shown: Double = 0

    func next(_ heard: Double) -> Double {
        shown = talkEasedLevel(shown: shown, heard: heard)
        return shown
    }
}
