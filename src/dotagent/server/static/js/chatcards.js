// Versioned data from show_cards. All labels and post text go into text nodes.
import { imageUrl } from "./api.js";
import { el } from "./dom.js";
import { cardChart } from "./chatcardchart.js";
import { t } from "./i18n.js";
import { PAGE_ANSWER_EVENT } from "./pageframe.js";
import { postCard } from "./postcard.js";
import { productsCard } from "./products.js";
import { toast } from "./ui.js";

export const POST_DRAFT_SETTLED = "post_draft_settled";

/** @typedef {{name: string, alt: string}} Media */
/** @typedef {import("./posts.js").Post} Post */
/** @typedef {import("./posts.js").PostDraft} PostDraft */
/** @typedef {{kind: "image_gallery", title: string, images: Media[]}} Gallery */
/** @typedef {{kind: "table", title: string, columns: string[], rows: string[][]}} Table */
/** @typedef {{kind: "choice", prompt: string, options: string[]}} Choice */
/** @typedef {import("./chatcardchart.js").Chart} Chart */
/** @typedef {import("./products.js").Products} Products */
/** @typedef {Post | PostDraft | Gallery | Table | Choice | Chart | Products} Card */
/** @typedef {import("./posts.js").DraftOutcome} DraftOutcome */
/** @typedef {{id: number, run_id: string, data: {version: number, cards: Card[]}}} CardsEvent */
/** @typedef {{run_id: string, data: {cards_event_id: number, card_index: number, status: string, text?: string, url?: string}}} DraftOutcomeEvent */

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

/** @param {Card} card */
function block(card) {
  switch (card.kind) {
    case "chart":
      return cardChart(card, cardTable);
    case "table":
      return el("section", { class: "chat-card" }, el("h3", null, card.title), cardTable(card.columns, card.rows));
    case "choice":
      return choice(card);
    case "image_gallery":
      return el("section", { class: "chat-card" }, el("h3", null, card.title), mediaRow(card.images));
    case "products":
      return productsCard(card);
  }
}

/** @param {CardsEvent} record @param {(index: number, settle: (outcome: DraftOutcome) => void) => void} register */
function chatCards(record, register) {
  const { data } = record;
  if (data.version !== 1 || !Array.isArray(data.cards)) {
    return null;
  }
  const nodes = el("div", { class: "chat-cards" });
  let drafts = /** @type {HTMLElement | null} */ (null);
  for (const [index, card] of data.cards.entries()) {
    if (card.kind === "post" || card.kind === "post_draft") {
      if (drafts === null) {
        drafts = el("div", { class: "chat-draft-carousel", role: "group", "aria-label": t("posts.row") });
        nodes.append(drafts);
      }
      const rendered = postCard(card);
      register(index, rendered.settle);
      drafts.append(rendered.node);
    } else {
      drafts = null;
      const node = block(card);
      if (node !== undefined) {
        nodes.append(node);
      }
    }
  }
  return nodes;
}

export function chatCardRenderer() {
  /** @type {Map<string, (outcome: DraftOutcome) => void>} */
  const drafts = new Map();
  return {
    /** @param {CardsEvent} record */
    show(record) {
      return chatCards(record, (index, settle) => drafts.set(`${record.run_id}:${record.id}:${index}`, settle));
    },
    /** @param {DraftOutcomeEvent} record */
    settle(record) {
      const { cards_event_id: id, card_index: index, status, text, url } = record.data;
      if (!Number.isSafeInteger(id) || id < 1 || !Number.isSafeInteger(index) || index < 0) {
        return;
      }
      const paint = drafts.get(`${record.run_id}:${id}:${index}`);
      if (status === "cancelled") {
        paint?.({ status });
      } else if (status === "published" && typeof text === "string" && text.trim() !== "" && typeof url === "string") {
        paint?.({ status, text, url });
      }
    },
  };
}
