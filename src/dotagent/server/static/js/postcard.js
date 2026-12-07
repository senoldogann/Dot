// Social posts a run showed (`show_cards`, kind "post", item 2188), drawn as their platform draws a post rather than as a
// report: the account's avatar, its name (or "Posted" / "Draft" for the owner's own), its handle, the text as written,
// a copy button and the card's action across its foot. A posted post has "Open on X"; a draft has "Use this draft",
// which writes the words into the message box and sends nothing. A reply carries the post it answers above it, the two
// joined by a thread line. Post cards next to each other swipe as one row. Every word goes in text nodes; avatars and
// media are the images the daemon stored, loaded by name with the key, once each (`imageUrl` keeps them).

import { imageUrl } from "./api.js";
import { copyText, el } from "./dom.js";
import { t } from "./i18n.js";
import { icon } from "./icons.js";
import { PAGE_ANSWER_EVENT } from "./pageframe.js";
import { handleText, platformName, postLink, postOf } from "./posts.js";
import { attempt, toast } from "./ui.js";

/** @typedef {import("./posts.js").Author} Author */
/** @typedef {import("./posts.js").Media} Media */
/** @typedef {import("./posts.js").Post} Post */
/** @typedef {import("./posts.js").PostDraft} PostDraft */

const STORED_IMAGE = /^[0-9a-f]{24}\.(png|jpg|webp|gif)$/;

/** The round face of an account: its stored avatar, else its first letter. @param {Author} author @param {string} fallback */
function face(author, fallback) {
  const letter = Array.from((author.name ?? author.handle).trim() || fallback)[0]?.toUpperCase() ?? "";
  const holder = el("span", { class: "post-avatar", "aria-hidden": "true" }, letter);
  if (author.avatar !== null && STORED_IMAGE.test(author.avatar)) {
    const image = /** @type {HTMLImageElement} */ (el("img", { alt: "", decoding: "async", width: "40", height: "40" }));
    image.addEventListener("load", () => holder.replaceChildren(image), { once: true });
    imageUrl(author.avatar).then((url) => image.setAttribute("src", url), () => {});
  }
  return holder;
}

/** The name line: the name (bold), the verified mark, the handle (quiet). @param {string} name @param {Author} author */
function who(name, author) {
  return el(
    "div",
    { class: "post-who" },
    el("strong", { class: "post-name" }, name),
    author.verified ? el("span", { class: "post-verified", role: "img", "aria-label": t("posts.verified") }, icon("badgeCheck")) : null,
    el("span", { class: "post-handle" }, handleText(author)),
  );
}

/** @param {Media[]} images */
function mediaRow(images) {
  return el(
    "div",
    { class: "post-media" },
    images.map(({ name, alt }) => {
      const image = el("img", { alt, decoding: "async" });
      if (STORED_IMAGE.test(name)) {
        imageUrl(name).then((url) => image.setAttribute("src", url), () => image.remove());
      }
      return image;
    }),
  );
}

/** Writes the draft's words into the chat's message box; a half-written message there is kept and the tap refused. @param {string} text */
function useDraft(text) {
  if (window.dispatchEvent(new CustomEvent(PAGE_ANSWER_EVENT, { cancelable: true, detail: { text, preserveDraft: true } }))) {
    toast("error", t("posts.openChat"));
  }
}

/** A button of the card's foot. @param {string} label @param {() => void} run */
function footButton(label, run) {
  return el("button", { class: "btn post-action", type: "button", onclick: run }, label);
}

/** A link of the card's foot, opened in a new tab. @param {string} label @param {string} href */
function footLink(label, href) {
  return el("a", { class: "btn post-action", href, target: "_blank", rel: "noopener noreferrer" }, label);
}

/**
 * A post's card.
 * @param {Post | PostDraft} card
 * @returns {HTMLElement}
 */
export function postCard(card) {
  const post = postOf(card);
  const node = el("article", { class: "chat-card post-card" });
  const owner = post.author ?? { name: null, handle: "", verified: false, avatar: null };
  const platform = platformName(post.platform);
  const label = owner.name ?? (post.state === "posted" ? t("posts.posted") : t("posts.draft"));
  const copy = el(
    "button",
    { class: "post-copy", type: "button", "aria-label": t("posts.copy"), title: t("posts.copy") },
    icon("copy"),
  );
  copy.addEventListener("click", () => attempt(async () => {
    await copyText(post.text);
    toast("ok", t("posts.copied"));
  }));
  const replied = post.in_reply_to;
  const thread = replied === null
    ? null
    : el(
        "div",
        { class: "post-entry post-replied" },
        el("div", { class: "post-rail" }, face(replied.author, platform), el("span", { class: "post-line", "aria-hidden": "true" })),
        who(replied.author.name ?? handleText(replied.author), replied.author),
        el("p", { class: "post-text post-replied-text" }, replied.text),
      );
  const own = el(
    "div",
    { class: replied === null ? "post-entry" : "post-entry post-answer" },
    face(owner, label),
    who(label, owner),
    el("span", { class: "post-tools" }, copy),
    el("p", { class: "post-text" }, post.text),
  );
  const href = post.state === "posted" ? postLink(post.url, post.platform) : null;
  node.dataset.state = post.state;
  node.dataset.platform = post.platform;
  node.setAttribute(
    "aria-label",
    t(post.state === "posted" ? "posts.postedOn" : replied === null ? "posts.draftOn" : "posts.replyOn", {
      platform,
      handle: handleText(post.state === "draft" && replied !== null ? replied.author : owner),
    }),
  );
  node.replaceChildren(
    ...[
      thread,
      own,
      post.media.length > 0 ? mediaRow(post.media) : null,
      post.note === null ? null : el("p", { class: "post-note" }, post.note),
      post.state === "draft"
        ? footButton(t("posts.useDraft"), () => useDraft(post.text))
        : href === null
          ? null
          : footLink(t("posts.openOn", { platform }), href),
    ].filter((part) => part !== null),
  );
  return node;
}
