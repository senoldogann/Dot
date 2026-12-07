import Foundation

/// A row of social posts a run showed in the conversation (`show_cards`, kind `post`, item 2188): the posts next to each
/// other in one `cards_shown` event, read again as the daemon's `Post` model checked them (`src/dotagent/tools/cards.py`)
/// and as the web's `posts.js` reads them, so that a malformed post is left out. An earlier Dot's `post_draft` is read as
/// the owner's draft.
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

    public struct Post: Sendable, Equatable, Identifiable {
        /// Its index among the cards of its `cards_shown` event, so a malformed card left out before it does not move it.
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

        /// The platform's own name ("X", "LinkedIn"), or what the card said.
        public var platformName: String { postPlatforms[platform]?.name ?? platform }
    }

    public let posts: [Post]

    public init(posts: [Post]) {
        self.posts = posts
    }

    /// The rows of posts of a `cards_shown` event, in their order: the posts next to each other make one row.
    public static func rows(of event: EventRecord) -> [ShownPosts] {
        guard event.kind == "cards_shown", let cards: [JSONValue] = event.data["cards"]?.array else { return [] }
        var rows: [ShownPosts] = []
        var row: [Post] = []
        for (index, card) in cards.enumerated() {
            if let post: Post = post(card, at: index) {
                row.append(post)
            } else if !isPost(card) {
                if !row.isEmpty { rows.append(ShownPosts(posts: row)) }
                row = []
            }
        }
        if !row.isEmpty { rows.append(ShownPosts(posts: row)) }
        return rows
    }

    /// Whether `card` is of a post kind, drawable or not: a malformed post leaves its row whole.
    static func isPost(_ card: JSONValue) -> Bool {
        card["kind"]?.string == "post" || card["kind"]?.string == "post_draft"
    }

    /// The `index`-th card of a `cards_shown` event as a post.
    static func post(_ card: JSONValue, at index: Int) -> Post? {
        switch card["kind"]?.string {
        case "post": current(card, at: index)
        case "post_draft": earlier(card, at: index)
        default: nil
        }
    }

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
            inReplyTo: replied, note: card["note"]?.string.flatMap { $0.isEmpty ? nil : $0 })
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
            url: nil, inReplyTo: nil, note: nil)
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

/// A platform a post card is on, as the daemon's `Post` card and the web's `postcard.js` know it: its own name and the
/// hosts of its posts' pages. A Mastodon post is on its author's own instance, which no table names: it opens nowhere.
struct PostPlatform: Sendable {
    let name: String
    let hosts: [String]
}

let postPlatforms: [String: PostPlatform] = [
    "x": PostPlatform(name: "X", hosts: ["x.com", "twitter.com"]),
    "linkedin": PostPlatform(name: "LinkedIn", hosts: ["linkedin.com"]),
    "facebook": PostPlatform(name: "Facebook", hosts: ["facebook.com"]),
    "threads": PostPlatform(name: "Threads", hosts: ["threads.net", "threads.com"]),
    "bluesky": PostPlatform(name: "Bluesky", hosts: ["bsky.app"]),
    "mastodon": PostPlatform(name: "Mastodon", hosts: []),
    "instagram": PostPlatform(name: "Instagram", hosts: ["instagram.com"]),
]

/// `address` as a post's page the phone may open: a plain https address (`productLink`) on `platform`'s own site (pure).
public func postLink(_ address: String, platform: String) -> URL? {
    guard let hosts: [String] = postPlatforms[platform]?.hosts, let url: URL = productLink(address),
        var host: String = url.host(percentEncoded: false)?.lowercased()
    else { return nil }
    if host.hasPrefix("www.") { host = String(host.dropFirst(4)) }
    return hosts.contains(where: { host == $0 || host.hasSuffix("." + $0) }) ? url : nil
}
