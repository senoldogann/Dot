// Versioned data from show_cards. All labels and post text go into text nodes.
import { imageUrl } from "./api.js";
import { el } from "./dom.js";
import { cardChart } from "./chatcardchart.js";
import { t } from "./i18n.js";
import { PAGE_ANSWER_EVENT } from "./pageframe.js";
import { postCard } from "./postcard.js";
import { draftOutcome } from "./posts.js";
import { productsCard } from "./products.js";
import { toast } from "./ui.js";

export const POST_DRAFT_SETTLED = "post_draft_settled";
// The post cards on the page, by their run, their `cards_shown` event and their index there, each with how it hears what
// became of its Share: a `post_draft_settled` comes on the run's stream (a run drawn live), in its stored events (a run
// drawn again) or on the lifecycle stream long after the run ended, and reaches the card it names however it was drawn.
// A card drawn again takes its place; those that left the page are dropped as the map grows.
const POST_CARDS_KEPT = 200;
/** @type {Map<string, {node: HTMLElement, settle: (outcome: DraftOutcome) => void}>} */
const postCards = new Map();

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
/** @typedef {{run_id: string, data: Record<string, unknown>}} DraftOutcomeEvent */

/** @param {string} key @param {{node: HTMLElement, settle: (outcome: DraftOutcome) => void}} card */
function keepPostCard(key, card) {
  if (postCards.size >= POST_CARDS_KEPT) {
    for (const [held, { node }] of postCards) {
      if (!node.isConnected) {
        postCards.delete(held);
      }
    }
  }
  postCards.set(key, card);
}

/** What became of a post card's Share (`post_draft_settled`), drawn on the card it names, if it is on the page.
 * @param {DraftOutcomeEvent} record */
export function settlePostCard(record) {
  const { cards_event_id: id, card_index: index } = record.data;
  if (typeof id !== "number" || !Number.isSafeInteger(id) || id < 1 || typeof index !== "number" || !Number.isSafeInteger(index) || index < 0) {
    return;
  }
  const outcome = draftOutcome(record.data);
  if (outcome !== null) {
    postCards.get(`${record.run_id}:${id}:${index}`)?.settle(outcome);
  }
}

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
  for (const [index, card] of data.cards.entries()) {
    if (card.kind === "post" || card.kind === "post_draft") {
      if (drafts === null) {
        drafts = el("div", { class: "chat-draft-carousel", role: "group", "aria-label": t("posts.row") });
        nodes.append(drafts);
      }
      const rendered = postCard(card, { runId: record.run_id, eventId: record.id, index });
      keepPostCard(`${record.run_id}:${record.id}:${index}`, rendered);
      drafts.append(rendered.node);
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
    /** @param {DraftOutcomeEvent} record */
    settle(record) {
      settlePostCard(record);
    },
  };
}
