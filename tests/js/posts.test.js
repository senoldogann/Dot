// The social post card (item 2188): which address opens a post, how an earlier Dot's draft is read as a post, and the
// handle as the card writes it. The card itself is drawn in the browser tests (tests/smoke/test_browser_chat_cards.py).

import assert from "node:assert/strict";
import { test } from "node:test";

import {
  draftOutcome,
  handleText,
  hiddenCharacters,
  outcomeOfShare,
  platformName,
  postLink,
  postOf,
  profileLink,
  publishedLink,
  settledLink,
  shareBlock,
} from "../../src/dotagent/server/static/js/posts.js";

test("a post opens only on its own platform's site, over plain https", () => {
  assert.equal(postLink("https://x.com/owner/status/1", "x"), "https://x.com/owner/status/1");
  assert.equal(postLink("https://mobile.twitter.com/owner/status/1", "x"), "https://mobile.twitter.com/owner/status/1");
  assert.equal(postLink("https://www.linkedin.com/feed/update/urn:li:activity:1", "linkedin"), "https://www.linkedin.com/feed/update/urn:li:activity:1");
  for (const [url, platform] of [
    ["https://x.com.evil.example/owner/status/1", "x"],
    ["https://evilx.com/owner/status/1", "x"],
    ["http://x.com/owner/status/1", "x"],
    ["javascript:alert(1)", "x"],
    ["https://me:pw@x.com/owner", "x"],
    ["https://x.com/owner/status/1", "linkedin"],
    ["https://x.com/owner/status/1", "mastodon"],
  ]) {
    assert.equal(postLink(url, platform), null, `${platform} ${url}`);
  }
  assert.equal(postLink(null, "x"), null);
});

test("an earlier Dot's post_draft is read as the owner's draft on its platform", () => {
  const media = [{ name: "0123456789abcdef01234567.png", alt: "Shot" }];
  assert.deepEqual(postOf({ kind: "post_draft", platform: " X ", account: "@owner_x", text: "Hi\n\nthere", media }), {
    kind: "post",
    platform: "x",
    state: "draft",
    text: "Hi\n\nthere",
    author: { name: null, handle: "owner_x", verified: false, avatar: null },
    url: null,
    in_reply_to: null,
    note: null,
    media,
  });
  assert.equal(postOf({ kind: "post_draft", platform: "Pinterest", account: "me", text: "Hi", media: [] }).platform, "Pinterest");
});

test("a handle is written with its @, and an account with none shows none", () => {
  assert.equal(handleText({ name: null, handle: "owner_x", verified: false, avatar: null }), "@owner_x");
  assert.equal(handleText({ name: "Owner", handle: "", verified: false, avatar: null }), "");
  assert.equal(platformName("linkedin"), "LinkedIn");
  assert.equal(platformName("bluesky"), "Bluesky");
  assert.equal(postLink("https://bsky.app/profile/owner.bsky.social/post/3k", "bluesky"), "https://bsky.app/profile/owner.bsky.social/post/3k");
  assert.equal(platformName("Mastodon"), "Mastodon");
});

test("a draft turns posted only on a post's own page: on X its status address with no query", () => {
  assert.equal(settledLink("https://x.com/owner_x/status/123", "x"), "https://x.com/owner_x/status/123");
  for (const bad of ["https://x.com/owner_x", "https://x.com/owner_x/status/1?ref=a", "https://x.com/owner_x/status/1#b", "https://example.test/owner_x/status/1"]) {
    assert.equal(settledLink(bad, "x"), null, bad);
  }
  assert.equal(settledLink("https://www.linkedin.com/feed/update/urn:li:activity:1", "linkedin"), "https://www.linkedin.com/feed/update/urn:li:activity:1");
});

// What became of a Share (item 2358): the daemon's `post_draft_settled` (`posts/shares.py` `settled_data`) as the card's state.
const SETTLED = { cards_event_id: 7, card_index: 1, share_id: "shr_1", url: null, error: null, due_at: null, handle: "owner_x" };

test("each state a share is in reads as the card's state, with only what that state shows", () => {
  assert.deepEqual(draftOutcome({ ...SETTLED, status: "queued", due_at: 1_800_000_000 }), {
    status: "queued",
    shareId: "shr_1",
    url: null,
    error: null,
    dueAt: 1_800_000_000,
    text: null,
    handle: "owner_x",
  });
  assert.equal(draftOutcome({ ...SETTLED, status: "sharing", due_at: 1_800_000_000 })?.dueAt, null, "only a queued share has a time");
  const posted = draftOutcome({ ...SETTLED, status: "published", url: "https://x.com/owner_x/status/9", text: "Hello" });
  assert.equal(posted?.url, "https://x.com/owner_x/status/9");
  assert.equal(posted?.text, "Hello");
  assert.equal(draftOutcome({ ...SETTLED, status: "failed", error: "The page asked for a sign-in." })?.error, "The page asked for a sign-in.");
  assert.equal(draftOutcome({ ...SETTLED, status: "unknown", error: "may have posted" })?.status, "unknown");
  assert.equal(draftOutcome({ ...SETTLED, status: "cancelled" })?.status, "cancelled");
  assert.deepEqual(draftOutcome({ cards_event_id: 7, card_index: 1, status: "draft", share_id: null, url: null, error: null, due_at: null, handle: null }), {
    status: "draft",
    shareId: null,
    url: null,
    error: null,
    dueAt: null,
    text: null,
    handle: null,
  });
  // An earlier Dot's word that a draft was published or cancelled, without the fields item 2356 added.
  assert.equal(draftOutcome({ cards_event_id: 7, card_index: 1, status: "cancelled" })?.status, "cancelled");
  assert.equal(draftOutcome({ status: "published", text: "Hi", url: "https://x.com/a/status/1" })?.shareId, null);
});

test("a settled word the card cannot draw is not read", () => {
  assert.equal(draftOutcome({ ...SETTLED, status: "posted" }), null);
  assert.equal(draftOutcome({ ...SETTLED, status: "published", url: "https://x.com/owner_x/status/9", text: " " }), null);
  assert.equal(draftOutcome({ ...SETTLED, status: "published", url: null, text: "Hello" }), null);
  assert.equal(draftOutcome({ ...SETTLED, status: "queued", due_at: "19:30" })?.dueAt, null);
});

test("the answer to a press reads as the event that follows it", () => {
  const record = { id: "shr_1", state: "queued", due_at: 1_800_000_000, url: null, error: null, text: "Hello", handle: "owner_x" };
  assert.equal(outcomeOfShare(record)?.status, "queued");
  assert.equal(outcomeOfShare(record)?.dueAt, 1_800_000_000);
  assert.equal(outcomeOfShare({ ...record, state: "shared", url: "https://x.com/owner_x/status/9" })?.status, "published");
  assert.equal(outcomeOfShare({ ...record, state: "discarded" })?.status, "cancelled");
  assert.equal(outcomeOfShare({ ...record, state: "lost" }), null);
});

test("hidden and direction-changing characters are found as the daemon finds them; emoji joiners and line breaks are not", () => {
  assert.deepEqual(hiddenCharacters("Plain words\nand a line"), []);
  assert.deepEqual(hiddenCharacters("Family 👨‍👩‍👧 and a flag 🏴\u{e0067}\u{e0062}\u{e0073}\u{e0063}\u{e0074}\u{e007f}"), []);
  assert.deepEqual(hiddenCharacters("Pay ‮evil‬ here​ and ​"), ["U+202E", "U+202C", "U+200B"]);
  assert.deepEqual(hiddenCharacters("tab\there\u0007"), ["U+0009", "U+0007"]);
});

/** @param {string} word */
const tags = (word) => Array.from(word, (letter) => String.fromCodePoint(0xe0000 + (letter.codePointAt(0) ?? 0))).join("");

test("the joiner, VS-16 and tags pass only inside an emoji, as the daemon's test_post_shares holds", () => {
  for (const shown of [
    "Family 👨‍👩‍👧, a coder 🧑🏽‍💻, a flag 🏳️‍🌈",
    "A heart ❤️, a key 1️⃣, a shout ‼️, a shake 🙂‍↔️",
    `England 🏴${tags("gbeng")}\u{e007f} and Wales 🏴${tags("gbwls")}\u{e007f}`,
  ]) {
    assert.deepEqual(hiddenCharacters(shown), [], shown);
  }
  assert.deepEqual(hiddenCharacters(`hi${tags("hi")}`), ["U+E0068", "U+E0069"]);
  assert.deepEqual(hiddenCharacters(`🏴${tags("ox")}\u{e007f}`), ["U+E006F", "U+E0078", "U+E007F"]);
  assert.deepEqual(hiddenCharacters("a︀ b\u{e0100} c️ ❤︎ 1️"), ["U+FE00", "U+E0100", "U+FE0F", "U+FE0E"]);
  assert.deepEqual(hiddenCharacters("a‍b"), ["U+200D"]);
  assert.deepEqual(hiddenCharacters("‍👩"), ["U+200D"]);
  assert.deepEqual(hiddenCharacters("👩‍"), ["U+200D"]);
});

/** @param {Partial<import("../../src/dotagent/server/static/js/posts.js").Post>} parts */
function draft(parts) {
  return { kind: /** @type {const} */ ("post"), platform: "x", state: /** @type {const} */ ("draft"), text: "Hi", author: null, url: null, in_reply_to: null, note: null, media: [], ...parts };
}

test("Share is off with its reason where the daemon would refuse the draft", () => {
  assert.equal(shareBlock(draft({}), true), null);
  assert.equal(shareBlock(draft({ platform: "mastodon" }), true), null);
  assert.equal(shareBlock(draft({ platform: "instagram" }), true), "posts.shareOffInstagram");
  assert.equal(shareBlock(draft({ media: [{ name: "0123456789abcdef01234567.png", alt: "Shot" }] }), true), "posts.shareOffMedia");
  assert.equal(shareBlock(draft({ text: "Hi‮" }), true), "posts.shareOffHidden");
  assert.equal(shareBlock(draft({ platform: "Pinterest" }), true), "posts.shareOffPlatform");
  assert.equal(shareBlock(draft({}), false), "posts.shareOffPlatform", "an earlier Dot's post_draft has no Share");
});

test("a share that may have been posted opens the account's own page on its platform", () => {
  assert.equal(profileLink("x", "owner_x"), "https://x.com/owner_x");
  assert.equal(profileLink("x", "@owner_x"), "https://x.com/owner_x");
  assert.equal(profileLink("bluesky", "owner.bsky.social"), "https://bsky.app/profile/owner.bsky.social");
  assert.equal(profileLink("threads", "owner"), "https://www.threads.net/@owner");
  assert.equal(profileLink("mastodon", "owner@Mastodon.Social"), "https://mastodon.social/@owner");
  for (const [platform, handle] of [["x", null], ["x", ""], ["x", "a/b"], ["x", "a@b.c"], ["mastodon", "owner"], ["mastodon", "a@b@c.d"], ["pinterest", "owner"]]) {
    assert.equal(profileLink(platform ?? "", handle ?? null), null, `${platform} ${handle}`);
  }
});

test("a published Mastodon post opens on the instance the account's handle names, at that user's post page", () => {
  const handle = "owner@Mastodon.Social";
  assert.equal(publishedLink("https://mastodon.social/@owner/113", "mastodon", handle), "https://mastodon.social/@owner/113");
  assert.equal(publishedLink("https://mastodon.social/@Owner/113/", "mastodon", "@owner@mastodon.social"), "https://mastodon.social/@Owner/113/");
  for (const [url, owner] of [
    ["https://evil.example/@owner/113", handle],
    ["https://mastodon.social.evil.example/@owner/113", handle],
    ["https://mastodon.social/@someone/113", handle],
    ["https://mastodon.social/@owner/113?x=1", handle],
    ["https://mastodon.social/@owner/113#a", handle],
    ["http://mastodon.social/@owner/113", handle],
    ["https://mastodon.social/@owner/113", "owner"],
    ["https://mastodon.social/@owner/113", null],
  ]) {
    assert.equal(publishedLink(url, "mastodon", owner), null, `${url} ${owner}`);
  }
  // The other platforms keep their own rule (`settledLink`), whatever the handle.
  assert.equal(publishedLink("https://x.com/owner_x/status/9", "x", "owner_x"), "https://x.com/owner_x/status/9");
  assert.equal(publishedLink("https://x.com/owner_x/status/9?ref=1", "x", "owner_x"), null);
});
