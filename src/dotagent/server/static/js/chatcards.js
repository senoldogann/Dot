// Versioned data from show_cards. All labels and post text go into text nodes.
import { actionCard } from "./actioncard.js";
import { imageUrl } from "./api.js";
import { el } from "./dom.js";
import { cardChart } from "./chatcardchart.js";
import { t } from "./i18n.js";
import { PAGE_ANSWER_EVENT } from "./pageframe.js";
import { postCard } from "./postcard.js";
import { productsCard } from "./products.js";
import { toast } from "./ui.js";

/** @typedef {{name: string, alt: string}} Media */
/** @typedef {import("./posts.js").Post} Post */
/** @typedef {import("./posts.js").PostDraft} PostDraft */
/** @typedef {{kind: "image_gallery", title: string, images: Media[]}} Gallery */
/** @typedef {{kind: "table", title: string, columns: string[], rows: string[][]}} Table */
/** @typedef {{kind: "choice", prompt: string, options: string[]}} Choice */
/** @typedef {import("./chatcardchart.js").Chart} Chart */
/** @typedef {import("./products.js").Products} Products */
/** @typedef {import("./actioncard.js").Action} Action */
/** @typedef {Post | PostDraft | Gallery | Table | Choice | Chart | Products | Action} Card */
/** @typedef {{id: number, run_id: string, data: {version: number, cards: Card[]}}} CardsEvent */

/** @param {string} label @param {() => void} action */
function button(label, action) {
  return el("button", { class: "btn", type: "button", onclick: action }, label);
}

/** @param {string[]} columns @param {(string | number)[][]} rows */
function cardTable(columns, rows) {
  return el(
    "div",
    { class: "chat-card-table" },
    el(
      "table",
      null,
      el("thead", null, el("tr", null, columns.map((column) => el("th", { scope: "col" }, column)))),
      el("tbody", null, rows.map((row) => el("tr", null, row.map((cell) => el("td", null, String(cell)))))),
    ),
  );
}

/** @param {Media[]} images */
function mediaRow(images) {
  return el(
    "div",
    { class: "chat-card-media" },
    images.map(({ name, alt }) => {
      const image = el("img", { alt, decoding: "async" });
      const caption = el("figcaption", null, alt);
      const figure = el("figure", null, image, caption);
      if (/^[0-9a-f]{24}\.(png|jpg|webp|gif)$/.test(name)) {
        imageUrl(name).then(
          (url) => image.setAttribute("src", url),
          () => {
            image.remove();
            caption.textContent = t("cards.imageUnavailable", { alt });
          },
        );
      }
      return figure;
    }),
  );
}

/** @param {Choice} card */
function choice(card) {
  const options = card.options.map((text) => button(text, () => {
    if (window.dispatchEvent(new CustomEvent(PAGE_ANSWER_EVENT, { cancelable: true, detail: { text, preserveDraft: true } }))) {
      toast("error", t("cards.openChatChoice"));
    }
  }));
  return el("section", { class: "chat-card" }, el("h3", null, card.prompt), el("div", { class: "chat-card-actions" }, options));
}

/** @param {Card} card
 * @param {Set<() => void>} holding what lets each chart go (cardChart) */
function block(card, holding) {
  switch (card.kind) {
    case "chart":
      return cardChart(card, cardTable, holding);
    case "table":
      return el("section", { class: "chat-card" }, el("h3", null, card.title), cardTable(card.columns, card.rows));
    case "choice":
      return choice(card);
    case "image_gallery":
      return el("section", { class: "chat-card" }, el("h3", null, card.title), mediaRow(card.images));
    case "products":
      return productsCard(card);
    case "action":
      return actionCard(card);
  }
}

/** @param {CardsEvent} record
 * @param {Set<() => void>} holding */
function chatCards(record, holding) {
  const { data } = record;
  if (data.version !== 1 || !Array.isArray(data.cards)) {
    return null;
  }
  const nodes = el("div", { class: "chat-cards" });
  let drafts = /** @type {HTMLElement | null} */ (null);
  for (const card of data.cards) {
    if (card.kind === "post" || card.kind === "post_draft") {
      if (drafts === null) {
        drafts = el("div", { class: "chat-draft-carousel", role: "group", "aria-label": t("posts.row") });
        nodes.append(drafts);
      }
      drafts.append(postCard(card));
    } else {
      drafts = null;
      const node = block(card, holding);
      if (node !== undefined) {
        nodes.append(node);
      }
    }
  }
  return nodes;
}

/** The renderer of one conversation's cards. Its charts hold the page's type follow until `dispose()` (item 2708): the
 * owner calls it when the conversation is left, whether or not a chart's row was ever opened, or `signal` aborts (the
 * page's, for turns drawn from history).
 * @param {AbortSignal | null} [signal] */
export function chatCardRenderer(signal = null) {
  /** @type {Set<() => void>} */
  const holding = new Set();
  const dispose = () => {
    for (const letGo of [...holding]) {
      letGo();
    }
    holding.clear();
  };
  signal?.addEventListener("abort", dispose, { once: true });
  return {
    /** @param {CardsEvent} record */
    show(record) {
      const nodes = chatCards(record, holding);
      // The page was left while the turn was being drawn: its charts are let go as they are made.
      if (signal?.aborted === true) {
        dispose();
      }
      return nodes;
    },
    dispose,
  };
}
