import Foundation

/// A row of social posts a run showed in the conversation (`show_cards`, kind `post`, item 2188): the posts next to each
/// other in one `cards_shown` event, read again as the daemon's `Post` model checked them (`src/dotagent/tools/cards.py`)
/// and as the web's `posts.js` reads them, so that a malformed post is left out. An earlier Dot's `post_draft` is read as
/// the owner's draft. What became of the owner's Share on a draft (item 2358) is read from the run's
/// `post_draft_settled` events into each post's `share`.
public struct ShownPosts: Sendable, Equatable {
    public struct Author: Sendable, Equatable {
        public let name: String?
        /// Without its `@`; empty for an account whose handle is not known.
        public let handle: String
        public let verified: Bool
        /// The avatar the daemon stored (`GET /api/images/{name}`), if the run gave one.
        public let avatar: String?

        /// "@handle", or empty for an account with none.
        public var handleText: String { handle.isEmpty ? "" : "@" + handle }
    }

    public struct Replied: Sendable, Equatable {
        public let author: Author
        public let text: String
    }

    public enum State: String, Sendable, Equatable {
        case draft
        case posted
    }

    /// Where the owner's Share of a draft stands, as the daemon says it (`posts/shares.py` `SettledStatus`): a draft
    /// again, waiting for its time, its run at work, posted, known not posted, maybe posted, discarded.
    public enum ShareStatus: String, Sendable, Equatable {
        case draft
        case queued
        case sharing
        case published
        case failed
        case unknown
        case cancelled
    }

    /// What a `post_draft_settled` event says of a draft's share (`settled_data`).
    public struct Share: Sendable, Equatable {
        public let status: ShareStatus
        /// The share Cancel and Try again name; `nil` for a draft again.
        public let shareId: String?
        /// The post's own page once published (checked as the web's `settledLink` checks it).
        public let url: URL?
        /// Why it failed or may have posted.
        public let error: String?
        /// When a queued share goes (epoch seconds).
        public let dueAt: Double?
        /// The words posted, once published.
        public let text: String?
        /// The account it goes out as, for "Open profile".
        public let handle: String?

        public init(status: ShareStatus, shareId: String?, url: URL?, error: String?, dueAt: Double?, text: String?, handle: String?) {
            self.status = status
            self.shareId = shareId
            self.url = url
            self.error = error
            self.dueAt = dueAt
            self.text = text
            self.handle = handle
        }
    }

    /// Why a draft cannot be shared, as the daemon refuses it (`PostShares.share`): the card says it before the press.
    public enum ShareBlock: Sendable, Equatable {
        /// An earlier Dot's draft, or a platform the daemon does not share on.
        case platform
        /// An Instagram post needs a picture, which a share cannot carry yet.
        case instagram
        /// A post with pictures.
        case media
        /// Characters the owner cannot see or that turn the text's direction.
        case hidden
    }

    public struct Post: Sendable, Equatable, Identifiable {
        /// Its index among the cards of its `cards_shown` event: what a Share names (`card_index`), so a malformed card
        /// left out before it does not move it.
        public let id: Int
        /// One of the daemon's platforms (`x`, `linkedin`, `facebook`, `threads`, `bluesky`, `mastodon`, `instagram`)
        /// for a post card; what an earlier Dot's draft said otherwise.
        public let platform: String
        public let state: State
        public let text: String
        public let author: Author
        /// The post's page, on its platform's own site; only a posted post has one.
        public let url: URL?
        public let inReplyTo: Replied?
        public let note: String?
        /// Whether the card carries pictures (a share cannot carry them yet).
        public let hasMedia: Bool
        /// Whether the stored card is a `post`, not an earlier Dot's `post_draft` (which has no Share).
        public let current: Bool
        /// What became of the owner's Share of this draft, as the run's last word on it says; `nil` for none.
        public let share: Share?

        /// The platform's own name ("X", "LinkedIn"), or what the card said.
        public var platformName: String { postPlatforms[platform]?.name ?? platform }

        /// Posted, as the card draws it: posted from the start, or a draft whose share was published.
        public var shownState: State { share?.status == .published ? .posted : state }
        public var shownText: String { share?.status == .published ? (share?.text ?? text) : text }
        public var shownURL: URL? { share?.status == .published ? share?.url : url }

        /// Why Share is off on this draft, or `nil` when it is on.
        public var shareBlock: ShareBlock? {
            guard current, postPlatforms[platform] != nil else { return .platform }
            if platform == "instagram" { return .instagram }
            if hasMedia { return .media }
            return hiddenCharacters(text).isEmpty ? nil : .hidden
        }

        /// The post with `share` as what became of its Share.
        func with(share: Share?) -> Post {
            Post(
                id: id, platform: platform, state: state, text: text, author: author, url: url, inReplyTo: inReplyTo, note: note,
                hasMedia: hasMedia, current: current, share: share)
        }
    }

    /// The run whose `cards_shown` event holds the row, and that event: what a Share names with each post's `id`.
    public let runId: String
    public let eventId: Int
    public let posts: [Post]

    public init(runId: String, eventId: Int, posts: [Post]) {
        self.runId = runId
        self.eventId = eventId
        self.posts = posts
    }

    /// The rows of posts of a `cards_shown` event, in their order: the posts next to each other make one row. Each post's
    /// share is what `settled` (the run's `post_draft_settled` events, in their order) last said of it.
    public static func rows(of event: EventRecord, settled: [EventRecord]) -> [ShownPosts] {
        guard event.kind == "cards_shown", let cards: [JSONValue] = event.data["cards"]?.array else { return [] }
        var rows: [ShownPosts] = []
        var row: [Post] = []
        for (index, card) in cards.enumerated() {
            if let post: Post = post(card, at: index, event: event.id, settled: settled) {
                row.append(post)
            } else if !isPost(card) {
                if !row.isEmpty { rows.append(ShownPosts(runId: event.runId, eventId: event.id, posts: row)) }
                row = []
            }
        }
        if !row.isEmpty { rows.append(ShownPosts(runId: event.runId, eventId: event.id, posts: row)) }
        return rows
    }

    /// Whether `card` is of a post kind, drawable or not: a malformed post leaves its row whole.
    static func isPost(_ card: JSONValue) -> Bool {
        card["kind"]?.string == "post" || card["kind"]?.string == "post_draft"
    }

    /// The `index`-th card of the `cards_shown` event `event` as a post, with what `settled` last said of its share.
    static func post(_ card: JSONValue, at index: Int, event: Int, settled: [EventRecord]) -> Post? {
        let read: Post?
        switch card["kind"]?.string {
        case "post": read = current(card, at: index)
        case "post_draft": read = earlier(card, at: index)
        default: read = nil
        }
        guard let read, read.state == .draft else { return read }
        return read.with(
            share: share(of: settled, event: event, index: read.id, platform: read.platform, handle: read.author.handle))
    }

    /// What the `post_draft_settled` events among `events` (in their order) last said of the share of the card `index` of
    /// the `cards_shown` event `event`: `nil` for nothing, or a draft again. A word the card cannot draw is passed over,
    /// as the web passes it: an unknown status, or one published without its words or at an address that is not its
    /// platform's post page (for Mastodon, the post page on the instance of the account the share went out as, its
    /// `handle`, else the card's own `handle`).
    public static func share(of events: [EventRecord], event: Int, index: Int, platform: String, handle: String) -> Share? {
        var found: Share?
        for record in events where record.kind == "post_draft_settled" {
            guard record.data["cards_event_id"]?.int == event, record.data["card_index"]?.int == index,
                let said: Share = settledShare(record.data, platform: platform, handle: handle)
            else { continue }
            found = said.status == .draft ? nil : said
        }
        return found
    }

    private static func settledShare(_ data: [String: JSONValue], platform: String, handle: String) -> Share? {
        guard let status: ShareStatus = data["status"]?.string.flatMap(ShareStatus.init(rawValue:)) else { return nil }
        let words: String? = data["text"]?.string.flatMap { $0.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty ? nil : $0 }
        let address: String? = data["url"]?.string
        let account: String? = nonEmpty(data["handle"]?.string) ?? nonEmpty(handle)
        let link: URL? = address.flatMap { publishedLink($0, platform: platform, handle: account) }
        if status == .published, words == nil || link == nil { return nil }
        return Share(
            status: status, shareId: nonEmpty(data["share_id"]?.string), url: status == .published ? link : nil,
            error: nonEmpty(data["error"]?.string), dueAt: status == .queued ? data["due_at"]?.double : nil, text: words,
            handle: nonEmpty(data["handle"]?.string))
    }

    private static func nonEmpty(_ value: String?) -> String? { value.flatMap { $0.isEmpty ? nil : $0 } }

    private static func current(_ card: JSONValue, at index: Int) -> Post? {
        guard let platform: String = card["platform"]?.string, postPlatforms[platform] != nil,
            let state: State = card["state"]?.string.flatMap(State.init(rawValue:)),
            let text: String = card["text"]?.string, !text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
        else { return nil }
        let replied: Replied? = card["in_reply_to"].flatMap { entry in
            guard let author: Author = author(entry["author"]), !author.handle.isEmpty,
                let words: String = entry["text"]?.string, !words.isEmpty
            else { return nil }
            return Replied(author: author, text: words)
        }
        if card["in_reply_to"]?.object != nil, replied == nil { return nil }
        return Post(
            id: index, platform: platform, state: state, text: text,
            author: author(card["author"]) ?? Author(name: nil, handle: "", verified: false, avatar: nil),
            url: state == .posted ? card["url"]?.string.flatMap { postLink($0, platform: platform) } : nil,
            inReplyTo: replied, note: card["note"]?.string.flatMap { $0.isEmpty ? nil : $0 },
            hasMedia: !(card["media"]?.array ?? []).isEmpty, current: true, share: nil)
    }

    private static func earlier(_ card: JSONValue, at index: Int) -> Post? {
        guard let platform: String = card["platform"]?.string, let account: String = card["account"]?.string,
            let text: String = card["text"]?.string, !text.isEmpty
        else { return nil }
        let lowered: String = platform.trimmingCharacters(in: .whitespaces).lowercased()
        return Post(
            id: index, platform: postPlatforms[lowered] != nil ? lowered : platform, state: .draft, text: text,
            author: Author(
                name: nil, handle: String(account.trimmingCharacters(in: .whitespaces).trimmingPrefix("@")), verified: false, avatar: nil),
            url: nil, inReplyTo: nil, note: nil, hasMedia: !(card["media"]?.array ?? []).isEmpty, current: false, share: nil)
    }

    private static func author(_ value: JSONValue?) -> Author? {
        guard let value, value.object != nil else { return nil }
        return Author(
            name: value["name"]?.string.flatMap { $0.isEmpty ? nil : $0 },
            handle: String((value["handle"]?.string ?? "").trimmingPrefix("@")),
            verified: value["verified"]?.bool ?? false,
            avatar: storedName(value["avatar"]?.string))
    }
}

/// A platform a post card is on, as the daemon's `posts/shares.py` and the web's `posts.js` know it: its own name, the
/// hosts of its posts' pages and where an account's own page is (`{handle}`). A Mastodon post is on its author's own
/// instance, which no table names: it opens nowhere, and its profile is on the handle's instance.
struct PostPlatform: Sendable {
    let name: String
    let hosts: [String]
    let profile: String?
}

let postPlatforms: [String: PostPlatform] = [
    "x": PostPlatform(name: "X", hosts: ["x.com", "twitter.com"], profile: "https://x.com/{handle}"),
    "linkedin": PostPlatform(name: "LinkedIn", hosts: ["linkedin.com"], profile: "https://www.linkedin.com/in/{handle}/"),
    "facebook": PostPlatform(name: "Facebook", hosts: ["facebook.com"], profile: "https://www.facebook.com/{handle}"),
    "threads": PostPlatform(name: "Threads", hosts: ["threads.net", "threads.com"], profile: "https://www.threads.net/@{handle}"),
    "bluesky": PostPlatform(name: "Bluesky", hosts: ["bsky.app"], profile: "https://bsky.app/profile/{handle}"),
    "mastodon": PostPlatform(name: "Mastodon", hosts: [], profile: nil),
    "instagram": PostPlatform(name: "Instagram", hosts: ["instagram.com"], profile: "https://www.instagram.com/{handle}/"),
]

/// `address` as a post's page the phone may open: a plain https address (`productLink`) on `platform`'s own site, as the
/// web's `postLink` reads it (pure).
public func postLink(_ address: String, platform: String) -> URL? {
    guard let hosts: [String] = postPlatforms[platform]?.hosts, let url: URL = productLink(address),
        var host: String = url.host(percentEncoded: false)?.lowercased()
    else { return nil }
    if host.hasPrefix("www.") { host = String(host.dropFirst(4)) }
    return hosts.contains(where: { host == $0 || host.hasSuffix("." + $0) }) ? url : nil
}

/// The address a daemon's word that a draft was posted may give, as the web's `settledLink` reads it: `postLink`'s, and on
/// X a post's own page alone (`/<handle>/status/<id>`, no query or fragment); `nil` for anything else (pure).
public func settledLink(_ address: String, platform: String) -> URL? {
    guard let url: URL = postLink(address, platform: platform) else { return nil }
    guard platform == "x" else { return url }
    let path: String = url.path(percentEncoded: true)
    let fits: Bool = path.wholeMatch(of: /\/[A-Za-z0-9_]{1,15}\/status\/\d+/) != nil
    return fits && url.query(percentEncoded: true) == nil && url.fragment(percentEncoded: true) == nil ? url : nil
}

/// The address a share's word that it was published may give, for the account `handle` it went out as, as the web's
/// `publishedLink` reads it: `settledLink`'s, and for Mastodon, whose posts are on the account's own instance, a plain
/// https address on the instance `handle` names (`user@instance`) at that user's post page (`/@user/<id>`, no query or
/// fragment), as the daemon accepts it (`posts/shares.py` `permalink_problem`); `nil` for anything else (pure).
public func publishedLink(_ address: String, platform: String, handle: String?) -> URL? {
    guard platform == "mastodon" else { return settledLink(address, platform: platform) }
    let bare: String = String((handle ?? "").trimmingCharacters(in: .whitespaces).trimmingPrefix("@"))
    let parts: [Substring] = bare.split(separator: "@", omittingEmptySubsequences: false)
    guard parts.count == 2, parts[0].wholeMatch(of: /[A-Za-z0-9_]{1,30}/) != nil,
        parts[1].wholeMatch(of: /[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+/) != nil,
        let url: URL = productLink(address), var host: String = url.host(percentEncoded: false)?.lowercased(), url.port == nil,
        url.query(percentEncoded: true) == nil, url.fragment(percentEncoded: true) == nil
    else { return nil }
    if host.hasPrefix("www.") { host = String(host.dropFirst(4)) }
    let instance: String = parts[1].lowercased()
    guard host == instance || host.hasSuffix("." + instance) else { return nil }
    let user: String = parts[0].lowercased()
    let path: String = url.path(percentEncoded: true).lowercased()
    let steps: [Substring] = path.split(separator: "/")
    guard steps.count == 2, steps[0] == "@" + user, steps[1].wholeMatch(of: /\d+/) != nil else { return nil }
    return url
}

/// The account's own page on its platform, for a share that may have been posted ("Open profile"), as the web's
/// `profileLink` writes it: `nil` without a handle or for one that is not a handle there (pure).
public func profileLink(platform: String, handle: String?) -> URL? {
    let bare: String = String((handle ?? "").trimmingCharacters(in: .whitespaces).trimmingPrefix("@"))
    if platform == "mastodon" {
        let parts: [Substring] = bare.split(separator: "@", omittingEmptySubsequences: false)
        guard parts.count == 2, parts[0].wholeMatch(of: /[A-Za-z0-9_]{1,30}/) != nil,
            parts[1].wholeMatch(of: /[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+/) != nil
        else { return nil }
        return URL(string: "https://\(parts[1].lowercased())/@\(parts[0])")
    }
    guard let pattern: String = postPlatforms[platform]?.profile, bare.wholeMatch(of: /[A-Za-z0-9._-]{1,100}/) != nil else { return nil }
    return URL(string: pattern.replacingOccurrences(of: "{handle}", with: bare))
}

/// The tags of the three subdivision flags Unicode recommends (England, Scotland, Wales), each after the black flag
/// and before the cancel tag: the only tags a draft may hold.
private let subdivisionFlags: [[UInt32]] = ["gbeng", "gbsct", "gbwls"].map { code in
    [0x1F3F4] + code.unicodeScalars.map { 0xE0000 + $0.value } + [0xE007F]
}
/// The symbols outside Unicode's So and Sm that have an emoji form: ‼ ⁉ ℹ 〰 〽.
private let emojiTextSymbols: Set<UInt32> = [0x203C, 0x2049, 0x2139, 0x3030, 0x303D]
private let keycapBases: Set<UInt32> = Set("#*0123456789".unicodeScalars.map(\.value))

/// Whether `scalar` is a symbol an emoji is drawn from: Unicode So, or Sm from the arrows on (Sm below them is
/// arithmetic, which has no emoji form).
private func pictograph(_ scalar: Unicode.Scalar?) -> Bool {
    guard let scalar else { return false }
    let category: Unicode.GeneralCategory = scalar.properties.generalCategory
    return category == .otherSymbol || (category == .mathSymbol && scalar.value >= 0x2190)
}

/// Whether the joiner or the VS-16 at `index` is part of an emoji: a joiner between two (after a pictograph, a skin
/// tone or VS-16 after a pictograph), a VS-16 after a symbol with an emoji form (a digit, `#` or `*` only before the
/// keycap).
private func insideEmoji(_ points: [Unicode.Scalar], _ index: Int) -> Bool {
    guard index > 0 else { return false }
    let before: Unicode.Scalar = points[index - 1]
    let after: Unicode.Scalar? = index + 1 < points.count ? points[index + 1] : nil
    if points[index].value == 0x200D {
        let ends: Bool = before.value == 0xFE0F
            ? index > 1 && pictograph(points[index - 2])
            : pictograph(before) || (0x1F3FB...0x1F3FF).contains(before.value)
        return ends && pictograph(after)
    }
    return pictograph(before) || emojiTextSymbols.contains(before.value)
        || (keycapBases.contains(before.value) && after?.value == 0x20E3)
}

/// The characters of `text` the owner cannot see or that turn its direction (Unicode Cc and Cf, and the variation
/// selectors), as `U+XXXX`, each once, as the daemon's `hidden_characters` finds them: a draft that holds one is not
/// shared (pure). A line break, the tags of the three subdivision flags, and the joiner and the VS-16 inside an emoji
/// are not counted; anywhere else they can carry words nobody sees, and are.
public func hiddenCharacters(_ text: String) -> [String] {
    var points: [Unicode.Scalar] = []
    let scalars: [Unicode.Scalar] = Array(text.unicodeScalars)
    var at: Int = 0
    while at < scalars.count {
        // A subdivision flag is kept as its black flag alone: its tags are the flag, not hidden words.
        let rest: ArraySlice<Unicode.Scalar> = scalars[at...]
        let flag: [UInt32]? = subdivisionFlags.first { rest.prefix($0.count).map(\.value) == $0 }
        points.append(scalars[at])
        at += flag?.count ?? 1
    }
    var found: [String] = []
    for (index, scalar) in points.enumerated() {
        let code: UInt32 = scalar.value
        if code == 0x0A { continue }
        if (code == 0x200D || code == 0xFE0F) && insideEmoji(points, index) { continue }
        let category: Unicode.GeneralCategory = scalar.properties.generalCategory
        let selector: Bool = (0xFE00...0xFE0F).contains(code) || (0xE0100...0xE01EF).contains(code)
        guard category == .control || category == .format || selector else { continue }
        let name: String = "U+" + String(format: "%04X", code)
        if !found.contains(name) { found.append(name) }
    }
    return found
}
