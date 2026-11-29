// Social posts a run showed (`show_cards`, kind "post", item 2188), drawn as their platform draws a post rather than as a
// report: the account's avatar, its name (or "Posted" / "Draft" for the owner's own), its handle, the text as written,
// a copy button and one action across the card's foot ("Open on X" for a posted post, "Use this draft" for a draft,
// which writes the words into the message box and sends nothing). A reply carries the post it answers above it, the two
// joined by a thread line. Post cards next to each other swipe as one row. Every word goes in text nodes; avatars and
// media are the images the daemon stored, loaded by name with the key, once each (`imageUrl` keeps them).

import { imageUrl } from "./api.js";
import { copyText, el } from "./dom.js";
import { t } from "./i18n.js";
import { icon } from "./icons.js";
import { PAGE_ANSWER_EVENT } from "./pageframe.js";
import { handleText, platformName, postLink, postOf, settledLink } from "./posts.js";
import { attempt, toast } from "./ui.js";

/** @typedef {import("./posts.js").Author} Author */
/** @typedef {import("./posts.js").Media} Media */
/** @typedef {import("./posts.js").Post} Post */
/** @typedef {import("./posts.js").PostDraft} PostDraft */
/** @typedef {import("./posts.js").DraftOutcome} DraftOutcome */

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

/**
 * A post's card, and how a daemon's word on the draft (`post_draft_settled`) changes it.
 * @param {Post | PostDraft} card
 * @returns {{node: HTMLElement, settle: (outcome: DraftOutcome) => void}}
 */
export function postCard(card) {
  const post = postOf(card);
  const node = el("article", { class: "chat-card post-card" });
  let settled = false;

  /** @param {Post} shown */
  function paint(shown) {
    const owner = shown.author ?? { name: null, handle: "", verified: false, avatar: null };
    const platform = platformName(shown.platform);
    const label = owner.name ?? (shown.state === "posted" ? t("posts.posted") : t("posts.draft"));
    const text = el("p", { class: "post-text" }, shown.text);
    const copy = el(
      "button",
      { class: "post-copy", type: "button", "aria-label": t("posts.copy"), title: t("posts.copy") },
      icon("copy"),
    );
    copy.addEventListener("click", () => attempt(async () => {
      await copyText(shown.text);
      toast("ok", t("posts.copied"));
    }));
    const replied = shown.in_reply_to;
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
      copy,
      text,
    );
    const href = shown.state === "posted" ? postLink(shown.url, shown.platform) : null;
    const action = shown.state === "draft"
      ? el("button", { class: "btn post-action", type: "button", onclick: () => useDraft(shown.text) }, t("posts.useDraft"))
      : href === null
        ? null
        : el("a", { class: "btn post-action", href, target: "_blank", rel: "noopener noreferrer" }, t(shown.platform === "x" ? "posts.openOnX" : "posts.openOnLinkedIn"));
    node.dataset.state = shown.state;
    node.dataset.platform = shown.platform;
    node.setAttribute(
      "aria-label",
      t(shown.state === "posted" ? "posts.postedOn" : replied === null ? "posts.draftOn" : "posts.replyOn", {
        platform,
        handle: handleText(shown.state === "draft" && replied !== null ? replied.author : owner),
      }),
    );
    node.replaceChildren(
      ...[
        thread,
        own,
        shown.media.length > 0 ? mediaRow(shown.media) : null,
        shown.note === null ? null : el("p", { class: "post-note" }, shown.note),
        action,
      ].filter((part) => part !== null),
    );
  }

  /** @param {DraftOutcome} outcome */
  function settle(outcome) {
    if (settled || post.state !== "draft") {
      return;
    }
    if (outcome.status === "cancelled") {
      paint(post);
      node.classList.add("post-cancelled");
      node.querySelector(".post-entry:not(.post-replied) .post-name")?.replaceChildren(t("posts.cancelled"));
      node.querySelector(".post-action")?.remove();
      node.querySelector(".post-copy")?.remove();
    } else {
      const shown = { ...post, state: /** @type {const} */ ("posted"), text: outcome.text, url: outcome.url };
      if (settledLink(outcome.url, post.platform) === null) {
        return;
      }
      paint(shown);
    }
    settled = true;
  }

  paint(post);
  return { node, settle };
}
