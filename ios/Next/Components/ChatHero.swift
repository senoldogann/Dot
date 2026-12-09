import DotEngine
import SwiftUI

/// The head of a chat with one speaker (item 2997, the owner's ask of 2026-12-09): the face of whom the chat is with, round and
/// centred, its name under it, at the very top of the conversation, where it scrolls away with the first messages. The web
/// draws the same (`.chat-hero`); a group chat has none, its faces stand beside its messages.
struct ChatHero: View {
    let id: String
    let look: AgentLook?
    let name: String

    var body: some View {
        VStack(spacing: Space.xs) {
            BotFace(id: id, look: look, size: Metric.heroFace)
            Text(name)
                .textRole(.headline)
                .fontWeight(.semibold)
                .foregroundStyle(Tone.text)
                .lineLimit(1)
        }
        .frame(maxWidth: .infinity)
        .padding(.top, Space.l)
        .padding(.bottom, Space.xs)
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(name)
        .accessibilityIdentifier("chat.hero")
    }
}
