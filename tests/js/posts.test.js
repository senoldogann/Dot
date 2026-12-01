// The social post card (item 2188): which address opens a post, how an earlier Dot's draft is read as a post, and the
// handle as the card writes it. The card itself is drawn in the browser tests (tests/smoke/test_browser_chat_cards.py).

import assert from "node:assert/strict";
import { test } from "node:test";

import { handleText, platformName, postLink, postOf, settledLink } from "../../src/dotagent/server/static/js/posts.js";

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
