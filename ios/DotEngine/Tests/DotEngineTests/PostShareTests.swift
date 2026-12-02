import XCTest

@testable import DotEngine

/// What became of the owner's Share of a post card (item 2358): the run's `post_draft_settled` events read into the
/// card's share, live and from the chat's view long after the run ended; Share off where the daemon would refuse the
/// draft; the daemon's question "Post as @…?".
final class PostShareTests: XCTestCase {
    private func event(_ id: Int, _ kind: String, _ data: [String: JSONValue]) -> EventRecord {
        EventRecord(id: id, runId: "run_a", ts: Double(id), kind: kind, data: data)
    }

    private func chat(_ events: [EventRecord], shown: [EventRecord]?) -> ChatProjection {
        var chat: ChatProjection = ChatProjection(threadId: "thr_1")
        let run: RunRecord = RunRecord(
            id: "run_a", threadId: "thr_1", goal: "Draft two posts", mode: "chat", model: "m", status: "done", createdAt: 1, finishedAt: 2,
            result: "Drafted.", parentRunId: nil, source: "ui", effort: nil, inputTokens: nil, outputTokens: nil, approvals: nil, followsReaction: nil)
        chat.view = ThreadView(
            revision: 1, thread: ThreadRecord(id: "thr_1", title: "Chat", source: "ui", createdAt: 1, updatedAt: 1, agentId: nil),
            summary: nil, runs: [run], older: false, newest: nil, newestEvents: [], newestEventsCut: false,
            queue: QueueView(held: false, messages: [], besideRunId: nil, besideThreadId: nil), asks: [], helpers: [], background: [],
            reactions: [], drafts: [], shownEvents: shown)
        for event in events {
            chat.runs[event.runId] = (chat.runs[event.runId] ?? RunTimeline()).adding(event) ?? chat.runs[event.runId]
        }
        chat.freshness = .live
        return chat
    }

    private var shown: EventRecord {
        let broken: JSONValue = .object(["kind": .string("post"), "platform": .string("x"), "state": .string("draft")])
        let draft: JSONValue = .object([
            "kind": .string("post"), "platform": .string("x"), "state": .string("draft"), "text": .string("Ship it."),
            "author": .object(["handle": .string("owner_x")]), "media": .array([]),
        ])
        return event(11, "cards_shown", ["version": .int(1), "cards": .array([broken, draft])])
    }

    private func said(_ id: Int, _ status: String, _ more: [String: JSONValue]) -> EventRecord {
        let base: [String: JSONValue] = [
            "cards_event_id": .int(11), "card_index": .int(1), "status": .string(status), "share_id": .string("shr_1"),
            "handle": .string("owner_x"), "url": .null, "error": .null, "due_at": .null,
        ]
        return event(id, "post_draft_settled", base.merging(more) { _, new in new })
    }

    private func share(_ events: [EventRecord]) -> ShownPosts.Share? {
        ShownPosts.rows(of: shown, settled: events).first?.posts.first?.share
    }

    /// Queued with its time, sharing, failed with its reason, may have posted, a draft again: each as the run's last word.
    func testEachStateIsWhatTheRunLastSaid() throws {
        XCTAssertNil(share([]))
        let queued: ShownPosts.Share = try XCTUnwrap(share([said(20, "queued", ["due_at": .double(1_800_000_000)])]))
        XCTAssertEqual(queued.status, .queued)
        XCTAssertEqual(queued.dueAt, 1_800_000_000)
        XCTAssertEqual(queued.shareId, "shr_1")
        let sharing: ShownPosts.Share? = share([said(20, "queued", [:]), said(21, "sharing", ["due_at": .double(1)])])
        XCTAssertEqual(sharing?.status, .sharing)
        XCTAssertNil(sharing?.dueAt, "only a queued share has a time")
        XCTAssertEqual(share([said(21, "failed", ["error": .string("Asked for a sign-in.")])])?.error, "Asked for a sign-in.")
        XCTAssertEqual(share([said(21, "unknown", [:])])?.handle, "owner_x")
        XCTAssertEqual(share([said(21, "cancelled", [:])])?.status, .cancelled)
        XCTAssertNil(share([said(20, "queued", [:]), said(21, "draft", ["share_id": .null])]), "a share taken back is a draft again")
        XCTAssertNil(share([said(21, "posted", [:])]), "a status the card does not know is passed over")
    }

    /// Posted at its own address with its words; a word published elsewhere is passed over, and one for another card
    /// does not touch this one. The card is named by its index among the event's cards, a malformed card before it left
    /// out; live in the run's timeline and from the view after the run ended, the conversation draws it the same.
    func testAPublishedShareIsPostedAtItsOwnAddress() throws {
        let posted: [EventRecord] = [
            said(21, "sharing", [:]),
            said(22, "published", ["url": .string("https://x.com/owner_x/status/9"), "text": .string("Ship it.")]),
        ]
        let post: ShownPosts.Post = try XCTUnwrap(ShownPosts.rows(of: shown, settled: posted).first?.posts.first)
        XCTAssertEqual(post.id, 1)
        XCTAssertEqual(post.shownState, .posted)
        XCTAssertEqual(post.shownURL?.absoluteString, "https://x.com/owner_x/status/9")
        XCTAssertEqual(post.shownText, "Ship it.")
        let offSite: EventRecord = said(23, "published", ["url": .string("https://x.com/owner_x/status/9?ref=1"), "text": .string("Hi")])
        XCTAssertEqual(share(posted + [offSite])?.url?.absoluteString, "https://x.com/owner_x/status/9")
        let other: EventRecord = event(24, "post_draft_settled", ["cards_event_id": .int(11), "card_index": .int(0), "status": .string("cancelled")])
        XCTAssertEqual(share(posted + [other])?.status, .published)
        for picture in [chat([shown] + posted, shown: nil), chat([], shown: [shown] + posted)] {
            let drawn: [TranscriptItem] = conversation(of: picture, pending: [], streaming: false, context: .none)
            guard case .posts(_, let row) = try XCTUnwrap(drawn.first(where: { $0.id == "posts:11:0" })) else { return XCTFail("no posts row") }
            XCTAssertEqual(row.runId, "run_a")
            XCTAssertEqual(row.eventId, 11)
            XCTAssertEqual(row.posts.first?.share?.status, .published)
        }
    }

    /// A Mastodon post is on its account's own instance: a published word turns the card to Posted at a post page on the
    /// instance the share's handle names, and nowhere else.
    func testAPublishedMastodonShareIsPostedOnItsAccountsInstance() throws {
        let toot: JSONValue = .object([
            "kind": .string("post"), "platform": .string("mastodon"), "state": .string("draft"), "text": .string("Ship it."), "media": .array([]),
        ])
        let row: EventRecord = event(11, "cards_shown", ["version": .int(1), "cards": .array([toot])])
        func posted(_ url: String, handle: String) -> ShownPosts.Share? {
            let word: EventRecord = event(
                20, "post_draft_settled",
                [
                    "cards_event_id": .int(11), "card_index": .int(0), "status": .string("published"), "share_id": .string("shr_1"),
                    "handle": .string(handle), "url": .string(url), "error": .null, "due_at": .null, "text": .string("Ship it."),
                ])
            return ShownPosts.rows(of: row, settled: [word]).first?.posts.first?.share
        }
        let share: ShownPosts.Share = try XCTUnwrap(posted("https://mastodon.social/@owner/113", handle: "owner@Mastodon.Social"))
        XCTAssertEqual(share.status, .published)
        XCTAssertEqual(share.url?.absoluteString, "https://mastodon.social/@owner/113")
        for url in [
            "https://evil.example/@owner/113", "https://mastodon.social.evil.example/@owner/113", "https://mastodon.social/@someone/113",
            "https://mastodon.social/@owner/113?x=1", "http://mastodon.social/@owner/113",
        ] {
            XCTAssertNil(posted(url, handle: "owner@mastodon.social"), url)
        }
        XCTAssertNil(posted("https://mastodon.social/@owner/113", handle: "owner"), "a handle with no instance names none")
        XCTAssertEqual(publishedLink("https://x.com/owner_x/status/9", platform: "x", handle: "owner_x")?.absoluteString, "https://x.com/owner_x/status/9")
    }

    /// The joiner, VS-16 and the tags pass only inside an emoji, as the daemon's `test_post_shares` and the web's
    /// `posts.test.js` hold: anywhere else they can carry words nobody sees.
    func testInvisibleTextIsFoundOutsideAnEmoji() {
        func tags(_ word: String) -> String {
            String(String.UnicodeScalarView(word.unicodeScalars.compactMap { Unicode.Scalar(0xE0000 + $0.value) }))
        }
        for shown in [
            "Family 👨\u{200D}👩\u{200D}👧, a coder 🧑🏽\u{200D}💻, a flag 🏳\u{FE0F}\u{200D}🌈",
            "A heart ❤\u{FE0F}, a key 1\u{FE0F}\u{20E3}, a shout ‼\u{FE0F}, a shake 🙂\u{200D}↔\u{FE0F}",
            "England 🏴\(tags("gbeng"))\u{E007F} and Wales 🏴\(tags("gbwls"))\u{E007F}",
        ] {
            XCTAssertEqual(hiddenCharacters(shown), [], shown)
        }
        XCTAssertEqual(hiddenCharacters("hi\(tags("hi"))"), ["U+E0068", "U+E0069"])
        XCTAssertEqual(hiddenCharacters("🏴\(tags("ox"))\u{E007F}"), ["U+E006F", "U+E0078", "U+E007F"])
        XCTAssertEqual(
            hiddenCharacters("a\u{FE00} b\u{E0100} c\u{FE0F} ❤\u{FE0E} 1\u{FE0F}"), ["U+FE00", "U+E0100", "U+FE0F", "U+FE0E"]
        )
        XCTAssertEqual(hiddenCharacters("a\u{200D}b"), ["U+200D"])
        XCTAssertEqual(hiddenCharacters("\u{200D}👩"), ["U+200D"])
        XCTAssertEqual(hiddenCharacters("👩\u{200D}"), ["U+200D"])
    }

    /// Hidden or direction-changing characters (but line breaks and what joins an emoji), Instagram, pictures and an
    /// earlier Dot's draft have Share off; the profile a share that may have been posted opens is the account's own page.
    func testShareIsOffWhereTheDaemonWouldRefuseTheDraft() {
        XCTAssertEqual(hiddenCharacters("Plain\nwords 👨\u{200D}👩\u{200D}👧 🏴\u{E0067}\u{E0062}\u{E0065}\u{E006E}\u{E0067}\u{E007F}"), [])
        XCTAssertEqual(hiddenCharacters("Pay \u{202E}evil\u{202C} \u{200B}x\u{200B}"), ["U+202E", "U+202C", "U+200B"])
        XCTAssertEqual(hiddenCharacters("tab\there"), ["U+0009"])
        func card(_ platform: String, _ text: String, media: Bool) -> JSONValue {
            .object([
                "kind": .string("post"), "platform": .string(platform), "state": .string("draft"), "text": .string(text),
                "media": .array(media ? [.object(["name": .string("0123456789abcdef01234567.png"), "alt": .string("a")])] : []),
            ])
        }
        let earlier: JSONValue = .object(["kind": .string("post_draft"), "platform": .string("x"), "account": .string("me"), "text": .string("Hi")])
        let cards: [JSONValue] = [
            card("x", "Hi", media: false), card("mastodon", "Hi", media: false), card("instagram", "Hi", media: false),
            card("x", "Hi", media: true), card("bluesky", "Hi\u{202E}", media: false), earlier,
        ]
        let row: EventRecord = event(11, "cards_shown", ["version": .int(1), "cards": .array(cards)])
        let blocks: [ShownPosts.ShareBlock?] = ShownPosts.rows(of: row, settled: []).first?.posts.map(\.shareBlock) ?? []
        XCTAssertEqual(blocks, [nil, nil, .instagram, .media, .hidden, .platform])
        XCTAssertEqual(profileLink(platform: "x", handle: "@owner_x")?.absoluteString, "https://x.com/owner_x")
        XCTAssertEqual(profileLink(platform: "mastodon", handle: "owner@Mastodon.Social")?.absoluteString, "https://mastodon.social/@owner")
        XCTAssertNil(profileLink(platform: "x", handle: nil))
        XCTAssertNil(profileLink(platform: "x", handle: "a/b"))
        XCTAssertNil(profileLink(platform: "mastodon", handle: "owner"))
    }

    /// The 422 of a Share that names no account of the owner's reads as the card's question, with the card's handle;
    /// the answer to a press reads as the event that follows it.
    func testAShareWithNoAccountSetAsksWhichOne() throws {
        let body: String = #"{"message":"no X account of yours is set","context":{"platform":"x","needs_handle":true,"suggested":"@owner_x"}}"#
        XCTAssertEqual(DaemonRequestError.status(path: "/api/post-shares", code: 422, body: body).handleAsk, HandleAsk(suggested: "owner_x"))
        XCTAssertNil(DaemonRequestError.status(path: "/api/post-shares", code: 409, body: body).handleAsk)
        XCTAssertNil(DaemonRequestError.status(path: "/api/post-shares", code: 422, body: #"{"message":"pictures","context":{}}"#).handleAsk)
        let answer: String = #"{"id":"shr_1","state":"queued","due_at":1800000000.5,"url":null,"error":null,"handle":"owner_x","text":"Ship it."}"#
        let record: PostShareRecord = try JSONDecoder().decode(PostShareRecord.self, from: Data(answer.utf8))
        XCTAssertEqual(record.share?.status, .queued)
        XCTAssertEqual(record.share?.dueAt, 1_800_000_000.5)
        let press: PostSharePress = PostSharePress(runId: "run_a", eventId: 11, cardIndex: 1, action: "share", handle: "owner_x")
        let sent: [String: JSONValue] = try JSONDecoder().decode([String: JSONValue].self, from: DaemonAPI.json(press))
        XCTAssertEqual(sent["run_id"], .string("run_a"))
        XCTAssertEqual(sent["card_index"], .int(1))
        XCTAssertEqual(sent["handle"], .string("owner_x"))
    }
}
