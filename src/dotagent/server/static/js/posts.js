// What the social post card (item 2188, `postcard.js`) reads of a post, pure so it can be tested alone
// (tests/js/posts.test.js): which address opens a post, how an earlier Dot's draft is read as a post, and the handle as
// the card writes it.

import { productLink } from "./products.js";

/**
 * @typedef {{name: string, alt: string}} Media
 * @typedef {{name: string | null, handle: string, verified: boolean, avatar: string | null}} Author
 * @typedef {{author: Author, text: string, url: string | null}} Replied
 * @typedef {{kind: "post", platform: string, state: "draft" | "posted", text: string, author: Author | null,
 *   url: string | null, in_reply_to: Replied | null, note: string | null, media: Media[]}} Post
 * @typedef {{kind: "post_draft", platform: string, account: string, text: string, media: Media[]}} PostDraft
 * @typedef {{status: "cancelled"} | {status: "published", text: string, url: string}} DraftOutcome
 */

/**
 * The platforms a post card knows, their names and the hosts of their posts' pages, as `cards.py` checks them (item
 * 2357, `posts/shares.py`). A Mastodon post is on its author's own instance, which no table names: it opens nowhere.
 */
const PLATFORMS = /** @type {Record<string, {name: string, hosts: string[]}>} */ ({
  x: { name: "X", hosts: ["x.com", "twitter.com"] },
  linkedin: { name: "LinkedIn", hosts: ["linkedin.com"] },
  facebook: { name: "Facebook", hosts: ["facebook.com"] },
  threads: { name: "Threads", hosts: ["threads.net", "threads.com"] },
  bluesky: { name: "Bluesky", hosts: ["bsky.app"] },
  mastodon: { name: "Mastodon", hosts: [] },
  instagram: { name: "Instagram", hosts: ["instagram.com"] },
});

/**
 * The card a stored event holds as a post: a `post` as it is, a `post_draft` of an earlier Dot as the owner's draft.
 * @param {Post | PostDraft} card
 * @returns {Post}
 */
export function postOf(card) {
  if (card.kind === "post") {
    return card;
  }
  const lowered = card.platform.trim().toLowerCase();
  return {
    kind: "post",
    platform: lowered in PLATFORMS ? lowered : card.platform,
    state: "draft",
    text: card.text,
    author: { name: null, handle: card.account.trim().replace(/^@/, ""), verified: false, avatar: null },
    url: null,
    in_reply_to: null,
    note: null,
    media: card.media,
  };
}

/** The platform's own name ("X", "LinkedIn"), or what the card said. @param {string} platform */
export function platformName(platform) {
  return PLATFORMS[platform]?.name ?? platform;
}

/**
 * The post's page as an address the browser may open: a plain https address (`productLink`) on its platform's own
 * site; `null` for anything else, which is then drawn without the action.
 * @param {string | null} url
 * @param {string} platform
 */
export function postLink(url, platform) {
  const hosts = PLATFORMS[platform]?.hosts;
  const href = url === null || hosts === undefined ? null : productLink(url);
  if (href === null || hosts === undefined) {
    return null;
  }
  const host = new URL(href).hostname.replace(/^www\./, "");
  return hosts.some((domain) => host === domain || host.endsWith(`.${domain}`)) ? href : null;
}

/**
 * The address a daemon's word that a draft was posted (`post_draft_settled`) may give: `postLink`'s, and on X a post's
 * own page alone (`/<handle>/status/<id>`, no query or fragment); `null` for anything else, which leaves the draft as it is.
 * @param {string} url
 * @param {string} platform
 */
export function settledLink(url, platform) {
  const href = postLink(url, platform);
  if (href === null || platform !== "x") {
    return href;
  }
  const parsed = new URL(href);
  return /^\/[A-Za-z0-9_]{1,15}\/status\/\d+$/.test(parsed.pathname) && parsed.search === "" && parsed.hash === "" ? href : null;
}

/** "@handle", or nothing for an account with none. @param {Author} author */
export function handleText(author) {
  return author.handle === "" ? "" : `@${author.handle}`;
}
