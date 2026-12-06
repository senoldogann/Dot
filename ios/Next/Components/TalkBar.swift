import SwiftUI

extension EnvironmentValues {
    /// The chat a composer's Talk button opens a session in (item 2739); `nil` shows no Talk button (a chat the Mac has
    /// not named yet, the gallery).
    @Entry var talkThread: String? = nil
}

/// Talk to Dot while it is on (item 2739), in the composer's place, as the web's panel over its box: the microphone is
/// on, the voice's state, what Dot heard and what it says, and End.
struct TalkBar: View {
    let starting: Bool
    let state: String
    let heard: String
    let said: String
    let end: () -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: Space.xs) {
            HStack(spacing: Space.xs) {
                Circle().fill(Tone.failure).frame(width: 8, height: 8).accessibilityHidden(true)
                Text(String(localized: "Microphone on", comment: "Talk: the bar says the microphone is on"))
                    .textRole(.label).foregroundStyle(Tone.text)
                if let words = stateWords {
                    Text(verbatim: "·").textRole(.label).foregroundStyle(Tone.tertiary).accessibilityHidden(true)
                    Text(words).textRole(.label).foregroundStyle(Tone.secondary)
                        .accessibilityIdentifier("talk.state")
                }
                Spacer(minLength: 0)
                Button(action: end) {
                    Text(String(localized: "End", comment: "Talk: the button that ends the spoken conversation"))
                        .textRole(.label).fontWeight(.semibold).foregroundStyle(Tone.onAction)
                        .padding(.horizontal, Space.m)
                        .frame(minHeight: Metric.sendDisc)
                        .background(Tone.action, in: Capsule())
                        .frame(minHeight: Metric.hit)
                        .contentShape(Rectangle())
                }
                .buttonStyle(.plain)
                .accessibilityIdentifier("talk.end")
            }
            .padding(.leading, Space.m - Space.xxs)
            if !heard.isEmpty {
                Text(heard).textRole(.body).foregroundStyle(Tone.secondary).lineLimit(2).truncationMode(.head)
                    .padding(.horizontal, Space.m - Space.xxs)
                    .accessibilityIdentifier("talk.heard")
            }
            if !said.isEmpty {
                Text(said).textRole(.body).foregroundStyle(Tone.text).lineLimit(3).truncationMode(.head)
                    .padding(.horizontal, Space.m - Space.xxs)
                    .accessibilityIdentifier("talk.said")
            }
        }
        .padding(.vertical, Space.xs)
        .frame(maxWidth: .infinity, alignment: .leading)
        .accessibilityElement(children: .contain)
        .accessibilityLabel(String(localized: "Talking to Dot", comment: "VoiceOver: the bar of a spoken conversation with Dot"))
        .accessibilityIdentifier("talk.bar")
    }

    private var stateWords: String? {
        if starting { return String(localized: "Connecting…", comment: "Settings: the link to the Mac is being opened") }
        switch state {
        case "listening": return String(localized: "Listening", comment: "Talk: the voice listens")
        case "thinking": return String(localized: "Thinking", comment: "Capsule: the run's model is thinking")
        case "speaking": return String(localized: "Speaking", comment: "Talk: the voice speaks")
        default: return nil
        }
    }
}
