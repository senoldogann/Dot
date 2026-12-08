import DotEngine
import SwiftUI

// Dot's welcome on an empty Dot (item 2185, the phone's side of item 2184): in Dot's new chat while there is no chat
// at all, the line under Dot's face is a message in Dot's own voice that streams in word by word, written by the app (no
// model is called), once for an empty Dot and at once after that or with Reduce Motion; over the composer, up to four
// starters drawn from what is set up, each filling the composer or opening Connect apps.

/// The welcome's words: Dot's name in them.
func welcomeWords(name: String) -> String {
    String(
        localized: "Hi! I'm \(name). I work for you on your Mac, even while you're away. Let's get started — what would you like me to do?",
        comment: "Welcome of an empty Dot, streamed under its face in a new chat; the argument is what the owner calls Dot")
}

/// The message, streamed into place. The task that streams it ends with the last word, or when the view goes.
struct WelcomeMessage: View {
    let text: String
    @Environment(\.accessibilityReduceMotion) private var reduceMotion: Bool
    @AppStorage(PrefKey.welcomeStreamed) private var streamed: Bool = false
    @State private var shown: String = ""

    var body: some View {
        // The whole text sets the height from the start, so the composer under it does not move as the words come.
        Text(text)
            .hidden()
            .overlay(alignment: .top) { Text(shown).frame(maxWidth: .infinity) }
            .textRole(.body)
            .foregroundStyle(Tone.text)
            .multilineTextAlignment(.center)
            .accessibilityElement(children: .ignore)
            .accessibilityLabel(text)
            .accessibilityIdentifier("welcome.message")
            .task(id: text) { await stream() }
    }

    private func stream() async {
        if reduceMotion || streamed {
            shown = text
            return
        }
        streamed = true
        shown = ""
        let chunks: [String] = welcomeChunks(text)
        let pauses: [Int] = welcomePauses(chunks)
        for (chunk, pause) in zip(chunks, pauses) {
            shown += chunk
            do {
                try await Task.sleep(for: .milliseconds(pause))
            } catch {
                // The view went: what is left is written at once, should it come back drawn from this state.
                shown = text
                return
            }
        }
    }
}

/// One starter: its glyph and its title, a row of the page's own ground with a hairline.
struct WelcomeStarterRow: View {
    let starter: WelcomeStarter
    let act: () -> Void

    var body: some View {
        Button(action: act) {
            HStack(spacing: Space.s) {
                Image(systemName: glyph).foregroundStyle(Tone.secondary).frame(width: Metric.iconSlot).accessibilityHidden(true)
                Text(title).textRole(.body).foregroundStyle(Tone.text).frame(maxWidth: .infinity, alignment: .leading)
                if starter == .google {
                    Image(systemName: "chevron.right").textRole(.footnote).foregroundStyle(Tone.tertiary).accessibilityHidden(true)
                }
            }
            .padding(.horizontal, Space.m)
            .frame(minHeight: Metric.hit)
            .background(Tone.card, in: RoundedRectangle(cornerRadius: Radius.inner, style: .continuous))
            .overlay(RoundedRectangle(cornerRadius: Radius.inner, style: .continuous).strokeBorder(Tone.separator, lineWidth: Space.hair))
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .accessibilityIdentifier("welcome.starter.\(starter.rawValue)")
    }

    private var glyph: String {
        switch starter {
        case .mail: "envelope"
        case .calendar: "calendar"
        case .google: "powerplug"
        case .downloads: "arrow.down.circle"
        case .abilities: "sparkles"
        }
    }

    var title: String {
        switch starter {
        case .mail: String(localized: "Summarise today's email", comment: "Welcome starter: fills the composer with a look at today's email")
        case .calendar: String(localized: "What's on my calendar today?", comment: "Welcome starter: fills the composer with a look at today's calendar")
        case .google: String(localized: "Connect Google", comment: "Welcome starter: opens Connect apps to connect Google")
        case .downloads: String(localized: "Tidy my Downloads folder", comment: "Welcome starter: fills the composer with a tidy-up of Downloads")
        case .abilities: String(localized: "What can you do on my Mac?", comment: "Welcome starter: fills the composer with a question about what Dot can do")
        }
    }
}

/// The words a starter puts in the composer; nil for Google's setup, which opens Connect apps.
func welcomePrompt(_ starter: WelcomeStarter) -> String? {
    switch starter {
    case .mail:
        String(localized: "Go through today's email and tell me what needs an answer from me and what can wait.", comment: "Welcome starter's message: today's email")
    case .calendar:
        String(localized: "What's on my calendar today? Point out anything I should prepare for.", comment: "Welcome starter's message: today's calendar")
    case .google: nil
    case .downloads:
        String(localized: "Look through my Downloads folder and suggest how to tidy it up. Don't move or delete anything yet.", comment: "Welcome starter's message: Downloads")
    case .abilities:
        String(localized: "What can you do for me on this Mac? Give me a few concrete examples I could try now.", comment: "Welcome starter's message: what Dot can do")
    }
}
