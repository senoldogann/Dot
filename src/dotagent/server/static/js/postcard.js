// Social posts a run showed (`show_cards`, kind "post", item 2188), drawn as their platform draws a post rather than as a
// report: the account's avatar, its name (or "Posted" / "Draft" for the owner's own), its handle, the text as written,
// a copy button and the card's actions across its foot. A posted post has "Open on X"; a draft has Discard and Share
// (Reply for a reply), which publish it through a share run (item 2358, `routes_post_shares.py`), and "Use this draft"
// in the card's menu, which writes the words into the message box and sends nothing. What became of a Share comes as
// `post_draft_settled` and is drawn on the card: its time and Cancel while queued, "Sharing…", "Posted" with Open on
// the platform, the reason and Try again, "May have been posted" with Open profile. The first Share on a platform with
// no account of the owner's set asks on the card which account to post as. A draft the daemon would refuse (hidden
// characters, pictures, Instagram) has Share off and says why. A reply carries the post it answers above it, the two
// joined by a thread line. Post cards next to each other swipe as one row. Every word goes in text nodes; avatars and
// media are the images the daemon stored, loaded by name with the key, once each (`imageUrl` keeps them).

import { experimentalBadge } from "./experimental.js";
import { ApiError, api, imageUrl } from "./api.js";
import { copyText, el, hourMinute } from "./dom.js";
import { t } from "./i18n.js";
import { icon } from "./icons.js";
import { openMenu } from "./menu.js";
import { PAGE_ANSWER_EVENT } from "./pageframe.js";
import { handleText, outcomeOfShare, platformName, postLink, postOf, profileLink, publishedLink, shareBlock } from "./posts.js";
import { attempt, toast } from "./ui.js";

/** @typedef {import("./posts.js").Author} Author */
/** @typedef {import("./posts.js").Media} Media */
/** @typedef {import("./posts.js").Post} Post */
/** @typedef {import("./posts.js").PostDraft} PostDraft */
/** @typedef {import("./posts.js").DraftOutcome} DraftOutcome */
/** The card's place in the run's events, which a press names: the run, its `cards_shown` event, the card's index there.
 * @typedef {{runId: string, eventId: number, index: number}} CardPlace */
/** The daemon asked which account to post as (422 `needs_handle`); `suggested` is the card's own handle, if it names one.
 * @typedef {{suggested: string}} HandleAsk */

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
 * A button of the card's foot: one of a pair (`plain`, or `primary` for Share), or the one action left (`wide`).
 * @param {string} label @param {"plain" | "primary" | "wide"} look @param {() => void} run @param {boolean} off
 */
function footButton(label, look, run, off) {
  return el(
    "button",
    { class: look === "primary" ? "btn primary" : look === "wide" ? "btn post-action" : "btn", type: "button", disabled: off ? "" : null, onclick: run },
    label,
    look === "primary" ? [" ", experimentalBadge()] : null,
  );
}

/** A link of the card's foot, opened in a new tab. @param {string} label @param {string} href */
function footLink(label, href) {
  return el("a", { class: "btn post-action", href, target: "_blank", rel: "noopener noreferrer" }, label);
}

/** A quiet line of the card's foot: where the share stands, or why it cannot go.
 * @param {string} text @param {"plain" | "busy" | "failed" | "off"} tone */
function statusLine(text, tone) {
  return el("p", { class: tone === "plain" ? "post-status" : `post-status post-status-${tone}`, role: "status" }, text);
}

/**
 * The 422 of a Share that says no account of the owner's is set for the platform, as the card's question; `null` for any
 * other failure.
 * @param {unknown} error
 * @returns {HandleAsk | null}
 */
function handleAsk(error) {
  if (!(error instanceof ApiError) || error.status !== 422) {
    return null;
  }
  const context = /** @type {Record<string, unknown> | null | undefined} */ (error.context);
  if (context?.needs_handle !== true) {
    return null;
  }
  return { suggested: typeof context.suggested === "string" ? context.suggested.replace(/^@/, "") : "" };
}

/**
 * A post's card, and how a daemon's word on the draft (`post_draft_settled`) changes it.
 * @param {Post | PostDraft} card
 * @param {CardPlace} place
 * @returns {{node: HTMLElement, settle: (outcome: DraftOutcome) => void}}
 */
export function postCard(card, place) {
  const post = postOf(card);
  const blocked = shareBlock(post, card.kind === "post");
  const node = el("article", { class: "chat-card post-card" });
  /** @type {DraftOutcome | null} */
  let outcome = null;
  /** @type {HandleAsk | null} */
  let asking = null;
  let busy = false;

  /** The owner's Share or Discard; `handle` is their yes to "Post as @…?". @param {"share" | "discard"} action @param {string | null} handle */
  function press(action, handle) {
    busy = true;
    paint();
    attempt(async () => {
      try {
        const record = await api.post("/api/post-shares", {
          run_id: place.runId,
          event_id: place.eventId,
          card_index: place.index,
          action,
          handle,
        });
        asking = null;
        // The event that follows says the same; one that came first already moved the card on.
        if (outcome === null) {
          outcome = outcomeOfShare(record);
        }
      } catch (error) {
        const asked = action === "share" ? handleAsk(error) : null;
        if (asked === null) {
          throw error;
        }
        asking = asked;
      } finally {
        busy = false;
        paint();
      }
    });
  }

  /** Cancel of a queued share, or Try again of a failed one. @param {"cancel" | "retry"} move @param {string} shareId */
  function change(move, shareId) {
    const from = outcome?.status;
    busy = true;
    paint();
    attempt(async () => {
      try {
        const record = await api.post(`/api/post-shares/${encodeURIComponent(shareId)}/${move}`, {});
        if (outcome?.status === from) {
          outcome = move === "cancel" ? null : outcomeOfShare(record);
        }
      } finally {
        busy = false;
        paint();
      }
    });
  }

  /** The card's menu: "Use this draft". @param {HTMLElement} button @param {string} text */
  function more(button, text) {
    const box = button.getBoundingClientRect();
    openMenu({
      label: t("posts.more"),
      items: [{ label: t("posts.useDraft"), icon: "pencil", run: () => useDraft(text) }],
      // Under the button, from its left edge: openMenu keeps the menu inside the window, at a phone's width too.
      at: { x: box.left, y: box.bottom + 4 },
      back: button,
      button,
    });
  }

  /** The question "Post as @…?", with a field for the handle when the card names none. */
  function askRow() {
    const platform = platformName(post.platform);
    const suggested = asking?.suggested ?? "";
    const field = suggested === ""
      ? /** @type {HTMLInputElement} */ (el("input", {
          class: "post-ask-input",
          type: "text",
          autocomplete: "off",
          spellcheck: "false",
          placeholder: t("posts.handlePlaceholder"),
          "aria-label": t("posts.accountOn", { platform }),
        }))
      : null;
    const yes = () => {
      const handle = (field?.value ?? suggested).trim().replace(/^@/, "");
      if (handle !== "") {
        press("share", handle);
      }
    };
    field?.addEventListener("keydown", (event) => {
      if (event.key === "Enter") {
        event.preventDefault();
        yes();
      }
    });
    return el(
      "div",
      { class: "post-ask" },
      statusLine(suggested === "" ? t("posts.whichAccount", { platform }) : t("posts.postAs", { handle: `@${suggested}` }), "plain"),
      field,
      el(
        "div",
        { class: "post-actions" },
        footButton(t("posts.notNow"), "plain", () => {
          asking = null;
          paint();
        }, busy),
        footButton(suggested === "" ? t("posts.share") : t("posts.yesShare"), "primary", yes, busy),
      ),
    );
  }

  /** The foot of a draft: Discard and Share, or where its share stands. @returns {Array<Node | null>} */
  function draftFoot() {
    const status = outcome?.status ?? "draft";
    const shareId = outcome?.shareId ?? null;
    switch (status) {
      case "queued":
        return [
          statusLine(outcome?.dueAt == null ? t("posts.queued") : t("posts.sharesAt", { time: hourMinute(outcome.dueAt) }), "plain"),
          shareId === null ? null : footButton(t("posts.cancelShare"), "wide", () => change("cancel", shareId), busy),
        ];
      case "sharing":
        return [statusLine(t("posts.sharing"), "busy")];
      case "failed":
        return [
          statusLine(outcome?.error ?? t("posts.shareFailed"), "failed"),
          shareId === null ? null : footButton(t("posts.tryAgain"), "wide", () => change("retry", shareId), busy),
        ];
      case "unknown": {
        const profile = profileLink(post.platform, outcome?.handle ?? post.author?.handle ?? null);
        return [
          statusLine(t("posts.mayHavePosted"), "failed"),
          profile === null ? null : footLink(t("posts.openProfile"), profile),
        ];
      }
      default:
        if (asking !== null) {
          return [askRow()];
        }
        return [
          blocked === null ? null : statusLine(t(blocked), "off"),
          el(
            "div",
            { class: "post-actions" },
            footButton(t("posts.discard"), "plain", () => press("discard", null), busy),
            footButton(post.in_reply_to === null ? t("posts.share") : t("posts.reply"), "primary", () => press("share", null), busy || blocked !== null),
          ),
        ];
    }
  }

  function paint() {
    const cancelled = outcome?.status === "cancelled";
    const published = outcome?.status === "published" && outcome.text !== null && outcome.url !== null;
    /** @type {Post} */
    const shown = published ? { ...post, state: "posted", text: outcome?.text ?? post.text, url: outcome?.url ?? null } : post;
    const owner = shown.author ?? { name: null, handle: "", verified: false, avatar: null };
    const platform = platformName(shown.platform);
    const label = cancelled ? t("posts.cancelled") : (owner.name ?? (shown.state === "posted" ? t("posts.posted") : t("posts.draft")));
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
    const drafting = shown.state === "draft" && !cancelled;
    const menu = drafting
      ? el("button", { class: "post-copy post-more", type: "button", "aria-label": t("posts.more"), title: t("posts.more"), "aria-haspopup": "menu" }, icon("ellipsis"))
      : null;
    menu?.addEventListener("click", () => more(/** @type {HTMLElement} */ (menu), shown.text));
    const tools = cancelled ? null : el("span", { class: "post-tools" }, copy, menu);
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
      tools,
      text,
    );
    const href = shown.state !== "posted" ? null : published ? publishedLink(shown.url ?? "", shown.platform, outcome?.handle ?? post.author?.handle ?? null) : postLink(shown.url, shown.platform);
    const foot = cancelled
      ? []
      : drafting
        ? draftFoot()
        : [href === null ? null : footLink(t("posts.openOn", { platform }), href)];
    node.dataset.state = shown.state;
    node.dataset.share = outcome?.status ?? (post.state === "draft" ? "draft" : "posted");
    node.dataset.platform = shown.platform;
    node.classList.toggle("post-cancelled", cancelled);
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
        ...foot,
      ].filter((part) => part !== null),
    );
  }

  /** @param {DraftOutcome} next */
  function settle(next) {
    if (post.state !== "draft") {
      return;
    }
    // A post said to be published at an address that is not its platform's post page leaves the card as it is.
    if (next.status === "published" && publishedLink(next.url ?? "", post.platform, next.handle ?? post.author?.handle ?? null) === null) {
      return;
    }
    outcome = next.status === "draft" ? null : next;
    asking = null;
    paint();
  }

  paint();
  return { node, settle };
}
