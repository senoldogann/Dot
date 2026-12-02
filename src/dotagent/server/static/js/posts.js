// What the social post card (item 2188, `postcard.js`) reads of a post, pure so it can be tested alone
// (tests/js/posts.test.js): which address opens a post, how an earlier Dot's draft is read as a post, the handle as the
// card writes it, and what became of the owner's Share (item 2358): the daemon's `post_draft_settled` read into the
// card's state, and why a draft cannot be shared, as the daemon refuses it (`posts/shares.py`).

import { productLink } from "./products.js";

/**
 * @typedef {{name: string, alt: string}} Media
 * @typedef {{name: string | null, handle: string, verified: boolean, avatar: string | null}} Author
 * @typedef {{author: Author, text: string, url: string | null}} Replied
 * @typedef {{kind: "post", platform: string, state: "draft" | "posted", text: string, author: Author | null,
 *   url: string | null, in_reply_to: Replied | null, note: string | null, media: Media[]}} Post
 * @typedef {{kind: "post_draft", platform: string, account: string, text: string, media: Media[]}} PostDraft
 * @typedef {"draft" | "queued" | "sharing" | "published" | "failed" | "unknown" | "cancelled"} ShareStatus
 * @typedef {{status: ShareStatus, shareId: string | null, url: string | null, error: string | null,
 *   dueAt: number | null, text: string | null, handle: string | null}} DraftOutcome
 */

/** The states a card hears, as `posts/shares.py` names them (`SettledStatus`). */
const SHARE_STATUSES = /** @type {ShareStatus[]} */ (["draft", "queued", "sharing", "published", "failed", "unknown", "cancelled"]);
/** A share's state in the store (`PostShareState`) as the card says it (`_STATUS_OF`). */
const STATUS_OF_STATE = /** @type {Record<string, ShareStatus>} */ ({
  queued: "queued",
  sharing: "sharing",
  shared: "published",
  failed: "failed",
  unknown: "unknown",
  discarded: "cancelled",
});
// The characters the owner cannot see (`hidden_characters` in `posts/shares.py`, the same rule): Unicode's control and
// format characters and the variation selectors. A draft may hold a line break, the joiner between two emoji, VS-16
// after a symbol with an emoji form, and the tags of the three subdivision flags Unicode recommends; anywhere else they
// can carry words nobody sees.
const HIDDEN = /[\p{Cc}\p{Cf}]/u;
const ZERO_WIDTH_JOINER = "‍";
const EMOJI_SELECTOR = "️";
const KEYCAP = "⃣";
const KEYCAP_BASES = new Set("#*0123456789");
// The symbols outside Unicode's So and Sm that have an emoji form: ‼ ⁉ ℹ 〰 〽.
const EMOJI_TEXT_SYMBOLS = new Set("‼⁉ℹ〰〽");
// Sm below this is arithmetic (+ < = > | ~ ± × ÷), which has no emoji form.
const FIRST_EMOJI_MATH = 0x2190;
const BLACK_FLAG = "\u{1f3f4}";
const SUBDIVISION_FLAGS = ["gbeng", "gbsct", "gbwls"].map(
  (code) => `${BLACK_FLAG}${Array.from(code, (letter) => String.fromCodePoint(0xe0000 + (letter.codePointAt(0) ?? 0))).join("")}\u{e007f}`,
);
// Where an account's own page is, for a share that may have been posted ("Open profile"); Mastodon's is on its instance.
const PROFILES = /** @type {Record<string, string>} */ ({
  x: "https://x.com/{handle}",
  linkedin: "https://www.linkedin.com/in/{handle}/",
  facebook: "https://www.facebook.com/{handle}",
  threads: "https://www.threads.net/@{handle}",
  bluesky: "https://bsky.app/profile/{handle}",
  instagram: "https://www.instagram.com/{handle}/",
});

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

/**
 * The address a share's word that it was published may give, for the account `handle` it went out as: `settledLink`'s,
 * and for Mastodon, whose posts are on the account's own instance, a plain https address on the instance `handle`
 * names (`user@instance`) at that user's post page (`/@user/<id>`, no query or fragment), as the daemon accepts it
 * (`posts/shares.py` `permalink_problem`); `null` for anything else, which leaves the draft as it is.
 * @param {string} url
 * @param {string} platform
 * @param {string | null} handle
 */
export function publishedLink(url, platform, handle) {
  if (platform !== "mastodon") {
    return settledLink(url, platform);
  }
  const [user = "", instance = "", ...rest] = (handle ?? "").trim().replace(/^@/, "").split("@");
  const href = productLink(url);
  if (href === null || rest.length > 0 || !/^[A-Za-z0-9_]{1,30}$/.test(user) || !/^[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+$/.test(instance)) {
    return null;
  }
  const parsed = new URL(href);
  const host = parsed.hostname.toLowerCase().replace(/^www\./, "");
  const domain = instance.toLowerCase();
  const onInstance = host === domain || host.endsWith(`.${domain}`);
  const page = new RegExp(`^/@${user}/\\d+/?$`, "i").test(parsed.pathname);
  return onInstance && page && parsed.search === "" && parsed.hash === "" && parsed.port === "" ? href : null;
}

/** "@handle", or nothing for an account with none. @param {Author} author */
export function handleText(author) {
  return author.handle === "" ? "" : `@${author.handle}`;
}

/** @param {unknown} value */
function textOrNull(value) {
  return typeof value === "string" && value !== "" ? value : null;
}

/**
 * The card's state a `post_draft_settled` event's data says (`settled_data`), or `null` for data that is not one: an
 * unknown status, or a published post without its words and address.
 * @param {Record<string, unknown>} data
 * @returns {DraftOutcome | null}
 */
export function draftOutcome(data) {
  const status = SHARE_STATUSES.find((known) => known === data.status);
  if (status === undefined) {
    return null;
  }
  const text = typeof data.text === "string" && data.text.trim() !== "" ? data.text : null;
  const url = textOrNull(data.url);
  if (status === "published" && (text === null || url === null)) {
    return null;
  }
  const due = data.due_at;
  return {
    status,
    shareId: textOrNull(data.share_id),
    url,
    error: textOrNull(data.error),
    dueAt: status === "queued" && typeof due === "number" && Number.isFinite(due) ? due : null,
    text,
    handle: textOrNull(data.handle),
  };
}

/**
 * The card's state the answer to a press says (a `PostShareRecord`), as the event that follows it will.
 * @param {Record<string, unknown>} record
 * @returns {DraftOutcome | null}
 */
export function outcomeOfShare(record) {
  const status = typeof record.state === "string" ? STATUS_OF_STATE[record.state] : undefined;
  if (status === undefined) {
    return null;
  }
  return draftOutcome({
    status,
    share_id: record.id,
    url: record.url,
    error: record.error,
    due_at: record.due_at,
    text: record.text,
    handle: record.handle,
  });
}

/**
 * The characters of `text` the owner cannot see or that turn its direction, as `U+XXXX`, each once, as the daemon finds
 * them (`hidden_characters`): a draft that holds one is not shared.
 * @param {string} text
 * @returns {string[]}
 */
export function hiddenCharacters(text) {
  const points = Array.from(SUBDIVISION_FLAGS.reduce((shown, flag) => shown.replaceAll(flag, BLACK_FLAG), text));
  const found = new Set();
  points.forEach((character, index) => {
    const code = character.codePointAt(0) ?? 0;
    const selector = (code >= 0xfe00 && code <= 0xfe0f) || (code >= 0xe0100 && code <= 0xe01ef);
    if (character === "\n" || !(HIDDEN.test(character) || selector)) {
      return;
    }
    if ((character === ZERO_WIDTH_JOINER || character === EMOJI_SELECTOR) && insideEmoji(points, index)) {
      return;
    }
    found.add(`U+${(character.codePointAt(0) ?? 0).toString(16).toUpperCase().padStart(4, "0")}`);
  });
  return [...found];
}

/**
 * Whether `character` is a symbol an emoji is drawn from: Unicode So, or Sm from the arrows on.
 * @param {string} character
 * @returns {boolean}
 */
function pictograph(character) {
  return /\p{So}/u.test(character) || (/\p{Sm}/u.test(character) && (character.codePointAt(0) ?? 0) >= FIRST_EMOJI_MATH);
}

/**
 * Whether the joiner or the VS-16 at `index` is part of an emoji: a joiner between two (after a pictograph, a skin
 * tone or VS-16 after a pictograph), a VS-16 after a symbol with an emoji form (a digit, `#` or `*` only before the
 * keycap).
 * @param {string[]} points
 * @param {number} index
 * @returns {boolean}
 */
function insideEmoji(points, index) {
  if (index === 0) {
    return false;
  }
  const before = points[index - 1] ?? "";
  const after = points[index + 1] ?? "";
  if (points[index] === ZERO_WIDTH_JOINER) {
    const code = before.codePointAt(0) ?? 0;
    const ends =
      before === EMOJI_SELECTOR
        ? index > 1 && pictograph(points[index - 2] ?? "")
        : pictograph(before) || (code >= 0x1f3fb && code <= 0x1f3ff);
    return after !== "" && ends && pictograph(after);
  }
  return pictograph(before) || EMOJI_TEXT_SYMBOLS.has(before) || (KEYCAP_BASES.has(before) && after === KEYCAP);
}

/**
 * Why the draft cannot be shared, as the key of the words the card says, or `null` when it can: an earlier Dot's draft
 * or a platform the daemon does not share on, Instagram (a post there needs a picture), a post with pictures, hidden
 * characters. The daemon refuses each of these itself (`PostShares.share`); the card says it before the press.
 * @param {Post} post
 * @param {boolean} current whether the stored card is a `post`, not an earlier Dot's `post_draft`
 * @returns {"posts.shareOffPlatform" | "posts.shareOffInstagram" | "posts.shareOffMedia" | "posts.shareOffHidden" | null}
 */
export function shareBlock(post, current) {
  if (!current || !(post.platform in PLATFORMS)) {
    return "posts.shareOffPlatform";
  }
  if (post.platform === "instagram") {
    return "posts.shareOffInstagram";
  }
  if (post.media.length > 0) {
    return "posts.shareOffMedia";
  }
  return hiddenCharacters(post.text).length > 0 ? "posts.shareOffHidden" : null;
}

/**
 * The account's own page on its platform, for a share that may have been posted ("Open profile"): `null` without a
 * handle, or for one that is not a handle there.
 * @param {string} platform
 * @param {string | null} handle
 * @returns {string | null}
 */
export function profileLink(platform, handle) {
  const bare = (handle ?? "").trim().replace(/^@/, "");
  if (platform === "mastodon") {
    const [user = "", instance = "", ...rest] = bare.split("@");
    const fits = rest.length === 0 && /^[A-Za-z0-9_]{1,30}$/.test(user) && /^[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+$/.test(instance);
    return fits ? `https://${instance.toLowerCase()}/@${user}` : null;
  }
  const pattern = PROFILES[platform];
  return pattern === undefined || !/^[A-Za-z0-9._-]{1,100}$/.test(bare) ? null : pattern.replace("{handle}", bare);
}
