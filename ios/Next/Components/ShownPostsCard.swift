import DotEngine
import SwiftUI
import UIKit

// Social posts a run showed (`show_cards`, kind "post", item 2188), drawn as the web's `postcard.js` draws them and as
// their platform sets a post rather than as a report: a row of cards that scrolls sideways and stops on a card, the next
// one peeking in. Each card is the account's round face, its name (or "Posted" / "Draft" for the owner's own) over its
// handle, a copy button, the text as written, a quiet note, and its actions across the foot. A posted post has "Open on
// X". A draft has Discard and Share (Reply for a reply), which publish it through a share run (item 2358), and "Use this
// draft" in the card's menu, which puts the words in the composer and sends nothing. What became of a Share
// (`post_draft_settled`, `ShownPosts.Post.share`) is drawn on the card: its time and Cancel while queued, "Sharing…",
// "Posted" with Open on the platform, the reason and Try again, "May have been posted" with Open profile. The first
// Share on a platform with no account of the owner's set asks on the card which account to post as. A draft the daemon
// would refuse has Share off and says why. A reply carries the post it answers above it, the two faces joined by a
// thread line.

/// A row of post cards. The cards of the row are as tall as the tallest, so their actions line up.
struct ShownPostsCard: View {
    let posts: ShownPosts
    /// Puts a draft's words in the composer (never over a half-written message).
    let use: (String) -> Void
    /// Says a copy was made.
    let copied: () -> Void

    var body: some View {
        ScrollView(.horizontal) {
            HStack(alignment: .top, spacing: Space.s) {
                ForEach(posts.posts) { post in
                    PostCard(post: post, runId: posts.runId, eventId: posts.eventId, use: use, copied: copied)
                        .frame(width: posts.posts.count == 1 ? Self.single : Self.width)
                        .frame(maxHeight: .infinity, alignment: .top)
                }
            }
            .fixedSize(horizontal: false, vertical: true)
            .scrollTargetLayout()
        }
        .scrollTargetBehavior(.viewAligned)
        .scrollIndicators(.hidden)
        .accessibilityElement(children: .contain)
        .accessibilityLabel(String(localized: "Posts", comment: "VoiceOver: a row of social post cards in the chat"))
        .accessibilityIdentifier("shownPosts")
    }

    /// A card's width in a row: one in sight with the next peeking in at a phone's width.
    static let width: CGFloat = 300
    /// A card alone in its row.
    static let single: CGFloat = 340
}

/// One post card.
private struct PostCard: View {
    let post: ShownPosts.Post
    let runId: String
    let eventId: Int
    let use: (String) -> Void
    let copied: () -> Void
    @Environment(AppModel.self) private var model: AppModel
    /// What the answer to the owner's last tap said, until the run's next word on the share comes.
    @State private var answered: ShownPosts.Share?
    /// The daemon asked which account to post as.
    @State private var ask: HandleAsk?
    @State private var handle: String = ""
    @State private var busy: Bool = false
    @State private var failure: String?

    /// Where the share stands as the card draws it; `nil` for a draft nobody pressed (or one taken back).
    private var share: ShownPosts.Share? {
        let said: ShownPosts.Share? = answered ?? post.share
        return said?.status == .draft ? nil : said
    }

    private var cancelled: Bool { share?.status == .cancelled }
    private var published: Bool { share?.status == .published && share?.url != nil }
    private var shownState: ShownPosts.State { published ? .posted : post.state }
    private var shownText: String { published ? (share?.text ?? post.text) : post.text }

    var body: some View {
        VStack(alignment: .leading, spacing: Space.m) {
            if let replied = post.inReplyTo {
                HStack(alignment: .top, spacing: Space.s) {
                    VStack(spacing: Space.xxs) {
                        PostFace(author: replied.author, fallback: post.platformName)
                        // The thread line, from the answered post's face down to the answer's.
                        Capsule().fill(Tone.separator).frame(width: 2).frame(maxHeight: .infinity)
                    }
                    VStack(alignment: .leading, spacing: Space.xxs) {
                        RepliedName(author: replied.author)
                        Text(replied.text)
                            .textRole(.body).foregroundStyle(Tone.text)
                            .lineLimit(8)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                }
                .accessibilityElement(children: .combine)
                HStack(alignment: .top, spacing: Space.s) {
                    PostFace(author: post.author, fallback: label)
                    VStack(alignment: .leading, spacing: Space.xxs) {
                        HStack(alignment: .top) {
                            OwnName(label: label, handle: post.author.handleText)
                            Spacer(minLength: Space.xs)
                            tools
                        }
                        words
                    }
                }
            } else {
                HStack(alignment: .center, spacing: Space.s) {
                    PostFace(author: post.author, fallback: label)
                    OwnName(label: label, handle: post.author.handleText)
                    Spacer(minLength: Space.xs)
                    tools
                }
                words
            }
            if let note = post.note {
                Text(note).textRole(.label).foregroundStyle(Tone.secondary).fixedSize(horizontal: false, vertical: true)
            }
            Spacer(minLength: 0)
            if !cancelled { foot }
        }
        .padding(Space.l)
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
        .background(cancelled ? Tone.nested : Tone.card, in: rounded(Radius.section - 4))
        .overlay(rounded(Radius.section - 4).strokeBorder(Tone.separator, lineWidth: Space.hair))
        .accessibilityElement(children: .contain)
        .accessibilityIdentifier("postCard")
        .onChange(of: post.share) { answered = nil }
    }

    /// The name line of the owner's own post: their name, else "Posted", "Draft" or "Cancelled".
    private var label: String {
        if cancelled { return String(localized: "Cancelled", comment: "Name line of a post card in the chat whose draft was discarded") }
        if let name = post.author.name { return name }
        return shownState == .posted
            ? String(localized: "Posted", comment: "Name line of the owner's own post card in the chat once it is posted")
            : String(localized: "Draft", comment: "Name line of the owner's own post card in the chat while it is a draft")
    }

    private var words: some View {
        Text(shownText)
            .textRole(.body).foregroundStyle(cancelled ? Tone.secondary : Tone.text)
            .fixedSize(horizontal: false, vertical: true)
            .accessibilityIdentifier("postText")
    }

    /// The copy button, and a draft's menu beside it.
    @ViewBuilder private var tools: some View {
        if !cancelled {
            HStack(spacing: 0) {
                copy
                if shownState == .draft { menu }
            }
            .padding(.vertical, -Space.s)
            .padding(.trailing, -Space.s)
        }
    }

    private var copy: some View {
        Button {
            UIPasteboard.general.string = shownText
            copied()
        } label: {
            Image(systemName: "doc.on.doc").font(.body).foregroundStyle(Tone.glyph)
                .frame(width: Metric.hit, height: Metric.hit)
                .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .accessibilityLabel(String(localized: "Copy the post", comment: "VoiceOver: the copy button of a post card in the chat"))
        .accessibilityIdentifier("postCopy")
    }

    private var menu: some View {
        Menu {
            Button(String(localized: "Use this draft", comment: "Post card menu: puts the draft's words in the composer"), systemImage: "pencil") {
                use(post.text)
            }
            .accessibilityIdentifier("postUse")
        } label: {
            Image(systemName: "ellipsis").font(.body).foregroundStyle(Tone.glyph)
                .frame(width: Metric.hit, height: Metric.hit)
                .contentShape(Rectangle())
        }
        .accessibilityLabel(String(localized: "More for this post", comment: "VoiceOver: the menu button of a post card in the chat"))
        .accessibilityIdentifier("postMore")
    }

    // MARK: The foot

    @ViewBuilder private var foot: some View {
        if shownState == .posted {
            if let url = published ? share?.url : post.url {
                Link(destination: url) { wideLabel(openTitle) }
                    .buttonStyle(.plain)
                    .accessibilityIdentifier("postOpen")
            }
        } else {
            VStack(alignment: .leading, spacing: Space.s) {
                if let failure { status(failure, tone: Tone.warn) }
                draftFoot
            }
        }
    }

    @ViewBuilder private var draftFoot: some View {
        switch share?.status {
        case .queued:
            status(queuedWords, tone: Tone.secondary)
            if let id = share?.shareId {
                wide(String(localized: "Cancel", comment: "Post card button: takes a share waiting for its time back to the draft")) { cancel(id) }
                    .accessibilityIdentifier("postCancel")
            }
        case .sharing:
            status(String(localized: "Sharing…", comment: "Post card: its share run is publishing it"), tone: Tone.secondary)
        case .failed:
            status(share?.error ?? String(localized: "It was not posted.", comment: "Post card: its share failed, with no reason given"), tone: Tone.warn)
            if let id = share?.shareId {
                wide(String(localized: "Try again", comment: "Post card button: tries a failed share again")) { retry(id) }
                    .accessibilityIdentifier("postRetry")
            }
        case .unknown:
            status(String(localized: "May have been posted: look at your profile.", comment: "Post card: the share may have gone out"), tone: Tone.warn)
            if let url = profileLink(platform: post.platform, handle: share?.handle ?? post.author.handle) {
                Link(destination: url) { wideLabel(String(localized: "Open profile", comment: "Post card button: opens the account's own page")) }
                    .buttonStyle(.plain)
                    .accessibilityIdentifier("postProfile")
            }
        default:
            ExperimentalBadge()
            if let ask {
                askFoot(ask)
            } else {
                if let block = post.shareBlock { status(blockWords(block), tone: Tone.secondary) }
                HStack(spacing: Space.s) {
                    wide(String(localized: "Discard", comment: "Post card button: sets the draft aside")) { press("discard", handle: nil) }
                        .accessibilityIdentifier("postDiscard")
                    primary(post.inReplyTo == nil ? shareTitle : String(localized: "Reply", comment: "Post card button: publishes the reply draft")) {
                        press("share", handle: nil)
                    }
                    .disabled(post.shareBlock != nil)
                    .opacity(post.shareBlock != nil ? 0.45 : 1)
                    .accessibilityIdentifier("postShare")
                }
            }
        }
    }

    /// "Post as @…?" with Yes, or a field for the handle where the card names none.
    @ViewBuilder private func askFoot(_ ask: HandleAsk) -> some View {
        if ask.suggested.isEmpty {
            status(
                String(localized: "Which \(post.platformName) account should Dot post as?", comment: "Post card: no account of the owner's is set for the platform; argument the platform"),
                tone: Tone.text)
            TextField(String(localized: "@handle", comment: "Post card: the placeholder of the field for the owner's handle"), text: $handle)
                .textInputAutocapitalization(.never)
                .autocorrectionDisabled()
                .textRole(.body)
                .padding(.horizontal, Space.s)
                .frame(minHeight: Metric.hit)
                .background(Tone.nested, in: rounded(Radius.inner))
                .accessibilityLabel(String(localized: "Your \(post.platformName) handle", comment: "VoiceOver: the field for the owner's handle on a post card; argument the platform"))
                .accessibilityIdentifier("postHandle")
                .onSubmit { answer(handle) }
        } else {
            status(String(localized: "Post as @\(ask.suggested)?", comment: "Post card: the daemon asks which account to post as; argument the handle"), tone: Tone.text)
        }
        HStack(spacing: Space.s) {
            wide(String(localized: "Not now", comment: "Post card button: leaves the question which account to post as")) { self.ask = nil }
            primary(ask.suggested.isEmpty ? shareTitle : String(localized: "Yes, share", comment: "Post card button: posts as the account it asked about")) {
                answer(ask.suggested.isEmpty ? handle : ask.suggested)
            }
            .accessibilityIdentifier("postAskYes")
        }
    }

    private var shareTitle: String { String(localized: "Share", comment: "Post card button: publishes the draft on its platform") }

    private var queuedWords: String {
        guard let due = share?.dueAt else { return String(localized: "Waiting to share", comment: "Post card: its share waits for its time") }
        let time: String = Date(timeIntervalSince1970: due).formatted(date: .omitted, time: .shortened)
        return String(localized: "Shares at \(time)", comment: "Post card: when its share goes; argument the time")
    }

    private func blockWords(_ block: ShownPosts.ShareBlock) -> String {
        switch block {
        case .platform: String(localized: "Dot cannot share on this platform.", comment: "Post card: Share is off for this platform")
        case .instagram:
            String(localized: "An Instagram post needs a picture, which Dot cannot share yet.", comment: "Post card: Share is off on Instagram")
        case .media: String(localized: "A post with pictures cannot be shared yet.", comment: "Post card: Share is off for a post with pictures")
        case .hidden:
            String(
                localized: "This draft holds characters you cannot see, so it is not shared: ask for it again.",
                comment: "Post card: Share is off for a draft with hidden characters")
        }
    }

    private var openTitle: String {
        String(localized: "Open on \(post.platformName)", comment: "Post card button: opens the posted post on its platform; argument the platform")
    }

    private func status(_ text: String, tone: Color) -> some View {
        Text(text).textRole(.label).foregroundStyle(tone).fixedSize(horizontal: false, vertical: true)
            .accessibilityIdentifier("postStatus")
    }

    private func wide(_ title: String, _ act: @escaping () -> Void) -> some View {
        Button(action: act) { wideLabel(title) }.buttonStyle(.plain).disabled(busy)
    }

    private func primary(_ title: String, _ act: @escaping () -> Void) -> some View {
        Button(action: act) {
            Text(title)
                .textRole(.label).fontWeight(.semibold).foregroundStyle(Tone.onAction)
                .frame(maxWidth: .infinity, minHeight: Metric.hit)
                .background(Tone.action, in: rounded(Radius.inner))
                .contentShape(rounded(Radius.inner))
        }
        .buttonStyle(.plain)
        .disabled(busy)
    }

    private func wideLabel(_ title: String) -> some View {
        Text(title)
            .textRole(.label).fontWeight(.semibold).foregroundStyle(Tone.text)
            .frame(maxWidth: .infinity, minHeight: Metric.hit)
            .background(Tone.nested, in: rounded(Radius.inner))
            .contentShape(rounded(Radius.inner))
    }

    // MARK: Taps

    private var macPlace: String { String(localized: "the chat on the web", comment: "Where on the Mac a chat's action is done") }

    private func answer(_ typed: String) {
        let bare: String = String(typed.trimmingCharacters(in: .whitespaces).trimmingPrefix("@"))
        guard !bare.isEmpty else { return }
        press("share", handle: bare)
    }

    private func press(_ action: String, handle: String?) {
        busy = true
        failure = nil
        Task {
            let pressed: PostSharePressed = await model.pressPostShare(
                PostSharePress(runId: runId, eventId: eventId, cardIndex: post.id, action: action, handle: handle))
            busy = false
            switch pressed {
            case .answered(let record):
                ask = nil
                if post.share == nil { answered = record.share }
            case .asks(let asked): ask = asked
            case .failed(let reason): failure = failureWords(reason, macPlace: macPlace)
            }
        }
    }

    private func cancel(_ id: String) {
        settle { await model.cancelPostShare(id) } taken: { _ in
            ShownPosts.Share(status: .draft, shareId: nil, url: nil, error: nil, dueAt: nil, text: nil, handle: nil)
        }
    }

    private func retry(_ id: String) {
        settle { await model.retryPostShare(id) } taken: { $0.share }
    }

    /// Cancel or Try again: what the answer says stands until the run's next word on the share.
    private func settle(
        _ call: @escaping () async -> Result<PostShareRecord, SettingsFailureBox>, taken: @escaping (PostShareRecord) -> ShownPosts.Share?
    ) {
        busy = true
        failure = nil
        Task {
            let outcome: Result<PostShareRecord, SettingsFailureBox> = await call()
            busy = false
            switch outcome {
            case .success(let record): answered = taken(record)
            case .failure(let box): failure = failureWords(box.failure, macPlace: macPlace)
            }
        }
    }
}

/// The owner's name line: the label (bold) over the handle (quiet).
private struct OwnName: View {
    let label: String
    let handle: String

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            Text(label).textRole(.body).fontWeight(.semibold).foregroundStyle(Tone.text).lineLimit(1)
            if !handle.isEmpty {
                Text(handle).textRole(.label).foregroundStyle(Tone.secondary).lineLimit(1)
            }
        }
    }
}

/// The answered post's name line: name, verified mark and handle on one line.
private struct RepliedName: View {
    let author: ShownPosts.Author

    var body: some View {
        HStack(spacing: Space.xxs) {
            Text(author.name ?? author.handleText).textRole(.body).fontWeight(.semibold).foregroundStyle(Tone.text).lineLimit(1)
                .layoutPriority(1)
            if author.verified {
                Image(systemName: "checkmark.seal.fill").font(.footnote).foregroundStyle(Color(uiColor: .systemBlue))
                    .accessibilityLabel(String(localized: "Verified", comment: "VoiceOver: the verified mark beside an account's name on a post card"))
            }
            if author.name != nil {
                Text(author.handleText).textRole(.label).foregroundStyle(Tone.secondary).lineLimit(1)
            }
        }
        .frame(minHeight: PostFace.side)
    }
}

/// An account's round face: its stored avatar, decoded small once (`AppModel.avatar`), else its first letter.
private struct PostFace: View {
    let author: ShownPosts.Author
    let fallback: String
    @Environment(AppModel.self) private var model: AppModel
    @State private var image: UIImage?

    static let side: CGFloat = 40

    var body: some View {
        ZStack {
            if let image {
                Image(uiImage: image).resizable().scaledToFill()
            } else {
                Tone.nested
                Text(String((author.name ?? (author.handle.isEmpty ? fallback : author.handle)).prefix(1)).uppercased())
                    .font(.system(size: Self.side * 0.42, weight: .semibold)).foregroundStyle(Tone.text)
            }
        }
        .frame(width: Self.side, height: Self.side)
        .clipShape(Circle())
        .accessibilityHidden(true)
        .task(id: author.avatar) {
            guard let name = author.avatar else { return }
            image = await model.avatar(named: name)
        }
    }
}
