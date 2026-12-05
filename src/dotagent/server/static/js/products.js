// Products a run compared (`show_cards`, kind "products", item 2123): a row of cards that scrolls sideways, each with
// its photo, its title on two lines, its price and its store. A tap opens the product's sheet (item 2124): the store,
// the photo large, the run's note, the price, "Open in store" (the product's page in the browser: opening a page buys
// nothing) and a box that asks the chat about this product, the product riding on the message as a "> quote". The
// sheet swipes between the products of its card. Every word is put in text nodes; photos are the images the daemon
// stored, loaded by name with the key, never a store's own address (Dot's content policy loads no other site).

import { experimentalBadge } from "./experimental.js";
import { imageUrl } from "./api.js";
import { copyText, el } from "./dom.js";
import { t, uiLocale } from "./i18n.js";
import { icon } from "./icons.js";
import { attempt, toast } from "./ui.js";

/** The event the sheet's box sends on the window, with a `ProductAsk` as its detail: the chat's page prevents it once
 * it heard it, so that a sheet nobody heard says so, and sets `taken` once it sends the message, so that the sheet
 * closes; a message the chat cannot send now leaves the sheet open, its words in its box. */
export const PRODUCT_ASK_EVENT = "dot:product-ask";

/** @typedef {{text: string, taken: boolean}} ProductAsk */

/**
 * @typedef {{title: string, price: number, currency: string, store: string, url: string, image: string | null,
 *   store_icon: string | null, note: string | null}} Product
 * @typedef {{kind: "products", title: string, items: Product[]}} Products
 */

const STORED_IMAGE = /^[0-9a-f]{24}\.(png|jpg|webp|gif)$/;

/**
 * The product's page as an address the browser may open: an https address of a named host with no user or password
 * in it, as the daemon checked; `null` for anything else, which is then drawn without a link.
 * @param {string} url
 */
export function productLink(url) {
  if (/[\s\p{Cc}]/u.test(url)) {
    return null;
  }
  let parsed;
  try {
    parsed = new URL(url);
  } catch (error) {
    if (error instanceof TypeError) {
      return null;
    }
    throw error;
  }
  return parsed.protocol === "https:" && parsed.hostname !== "" && parsed.username === "" && parsed.password === "" ? parsed.href : null;
}

/**
 * The price in the page's locale and the product's currency, a whole price with no cents ("€2,709", "€3,599.99";
 * "2.709 €" in Turkish).
 * @param {number} price
 * @param {string} currency
 * @param {string} locale
 */
export function productPrice(price, currency, locale) {
  const whole = Number.isInteger(price);
  return new Intl.NumberFormat(locale, { style: "currency", currency, minimumFractionDigits: whole ? 0 : 2, maximumFractionDigits: whole ? 0 : 2 }).format(price);
}

/**
 * The quote a question about the product carries (the composer's "> quote", item 1972): its title; its price, store,
 * note and site on one line. These are the words the sheet shows over its box before the owner sends, so nothing the
 * run wrote rides on the owner's message unseen: the site is the link's host alone, never its whole address (the run
 * has the address in the card it showed).
 * @param {Product} product
 * @param {string} locale
 */
export function productQuote(product, locale) {
  const site = productLink(product.url) === null ? null : new URL(product.url).hostname;
  const facts = [productPrice(product.price, product.currency, locale), product.store, product.note, site].filter((part) => part !== null && part !== "");
  return [product.title, facts.join(" · ")].map((line) => `> ${line.replace(/\s+/g, " ").trim()}`).join("\n");
}

/**
 * The message the sheet's box sends: the product's quote, a blank line, then the owner's words.
 * @param {Product} product
 * @param {string} words
 * @param {string} locale
 */
export function productQuestion(product, words, locale) {
  return `${productQuote(product, locale)}\n\n${words.trim()}`;
}

/** @param {HTMLImageElement} image @param {string | null} name @param {() => void} missing */
function load(image, name, missing) {
  if (name === null || !STORED_IMAGE.test(name)) {
    missing();
    return;
  }
  imageUrl(name).then((url) => image.setAttribute("src", url), missing);
}

/** The store's mark: its icon the run saved, or the first letter of its name. @param {Product} product */
function storeMark(product) {
  const letter = Array.from(product.store.trim())[0]?.toUpperCase() ?? "";
  const mark = el("span", { class: "product-store-mark", "aria-hidden": "true" }, letter);
  if (product.store_icon !== null) {
    const image = /** @type {HTMLImageElement} */ (el("img", { alt: "", decoding: "async" }));
    load(image, product.store_icon, () => image.remove());
    image.addEventListener("load", () => mark.replaceChildren(image), { once: true });
  }
  return mark;
}

/** The product's photo, or a quiet frame with an image glyph when it has none. @param {Product} product @param {string} className */
function photo(product, className) {
  const frame = el("div", { class: className });
  const image = /** @type {HTMLImageElement} */ (el("img", { alt: product.title, decoding: "async" }));
  frame.append(image);
  load(image, product.image, () => {
    frame.classList.add("product-photo-none");
    frame.replaceChildren(icon("image"));
  });
  return frame;
}

/**
 * The products of a stored card that can be drawn, read again as the phone reads them (`ShownProducts`): a finite
 * price of 0 or more, a three-letter currency and a plain https link; any other item is left out, so one bad item
 * never takes the card or the event's other cards with it. The daemon refuses all of these before storing a card.
 * @param {Products} card
 * @returns {Products}
 */
export function drawableProducts(card) {
  const items = Array.isArray(card.items)
    ? card.items.filter(
        (item) =>
          typeof item.title === "string" && item.title !== "" && typeof item.store === "string" && item.store !== "" &&
          Number.isFinite(item.price) && item.price >= 0 && typeof item.currency === "string" && /^[A-Z]{3}$/.test(item.currency) &&
          typeof item.url === "string" && productLink(item.url) !== null,
      )
    : [];
  return { kind: "products", title: card.title, items };
}

/**
 * A products card: its title read by a screen reader, its products in a row that scrolls sideways and stops on a card;
 * nothing when none of its products can be drawn.
 * @param {Products} stored
 */
export function productsCard(stored) {
  const card = drawableProducts(stored);
  if (card.items.length === 0) {
    return undefined;
  }
  const locale = uiLocale();
  const row = el("div", { class: "products-row", role: "list" });
  for (const [index, product] of card.items.entries()) {
    const price = productPrice(product.price, product.currency, locale);
    const tile = el(
      "button",
      {
        class: "product-tile",
        type: "button",
        "aria-label": t("products.open", { title: product.title, price, store: product.store }),
        "aria-haspopup": "dialog",
        onclick: () => openProductSheet(card, index, tile),
      },
      photo(product, "product-tile-photo"),
      el(
        "span",
        { class: "product-tile-body" },
        el("span", { class: "product-tile-title" }, product.title),
        el("span", { class: "product-tile-price" }, price, product.note === null ? null : el("span", { class: "product-tile-note" }, product.note)),
        el("span", { class: "product-store" }, storeMark(product), el("span", { class: "product-store-name" }, product.store)),
      ),
    );
    row.append(el("div", { role: "listitem" }, tile));
  }
  return el("section", { class: "chat-products", "aria-label": card.title }, experimentalBadge(), row);
}

/**
 * The sheet of the card's product at `index`, over the page: a dialog, so that the focus stays in it, Escape closes
 * it and the focus goes back to the tile that opened it. A swipe or the arrow keys go to the card's other products.
 * @param {Products} card
 * @param {number} index
 * @param {HTMLElement} opener
 */
function openProductSheet(card, index, opener) {
  const opened = performance.now();
  const locale = uiLocale();
  const { items } = card;
  let current = index;

  const chip = el("span", { class: "product-store-chip" });
  const close = el("button", { class: "product-round", type: "button", "aria-label": t("products.close"), onclick: () => dialog.close() }, icon("x"));
  const share = el("button", { class: "product-round", type: "button", "aria-label": t("products.share"), onclick: () => shareProduct(items[current]) }, icon("upload"));
  const head = el("div", { class: "product-sheet-head" }, close, chip, share);

  const track = el("div", { class: "product-sheet-track" });
  for (const [at, product] of items.entries()) {
    const link = productLink(product.url);
    track.append(el(
      "article",
      { class: "product-slide", "aria-label": product.title, "aria-roledescription": t("products.slide"), "data-index": String(at) },
      photo(product, "product-sheet-photo"),
      el(
        "div",
        { class: "product-sheet-body" },
        el("h2", { class: "product-sheet-title" }, product.title),
        product.note === null ? null : el("p", { class: "product-sheet-note" }, product.note),
        el("p", { class: "product-sheet-price" }, productPrice(product.price, product.currency, locale)),
        link === null
          ? null
          : el("a", { class: "btn primary product-sheet-open", href: link, target: "_blank", rel: "noopener noreferrer" }, t("products.openInStore"), icon("external")),
      ),
    ));
  }

  const dots = el("div", { class: "product-sheet-dots", "aria-hidden": "true" }, items.map(() => el("span", null)));
  const previous = el("button", { class: "product-round product-step", type: "button", "aria-label": t("products.previous"), onclick: () => go(current - 1) }, icon("chevronLeft"));
  const next = el("button", { class: "product-round product-step", type: "button", "aria-label": t("products.next"), onclick: () => go(current + 1) }, icon("chevronLeft"));
  next.classList.add("product-step-next");
  const steps = items.length > 1 ? el("div", { class: "product-sheet-steps" }, previous, dots, next) : null;

  const box = /** @type {HTMLTextAreaElement} */ (el("textarea", { class: "product-ask-box", rows: "1", maxlength: "4000", placeholder: t("products.ask"), "aria-label": t("products.ask") }));
  const send = el("button", { class: "product-ask-send", type: "submit", "aria-label": t("products.send"), disabled: true }, icon("arrowUp"));
  // What rides on the message as its quote, shown as it will be sent, for the product in sight.
  const quote = el("p", { class: "product-ask-quote", "aria-label": t("products.quoteLabel") });
  const ask = el("form", { class: "product-ask" }, quote, box, send);
  box.addEventListener("input", () => {
    send.toggleAttribute("disabled", box.value.trim() === "");
    box.style.height = "auto";
    box.style.height = `${Math.min(box.scrollHeight, 132)}px`;
  });
  box.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing && !window.matchMedia("(pointer: coarse)").matches) {
      event.preventDefault();
      ask.requestSubmit();
    }
  });
  ask.addEventListener("submit", (event) => {
    event.preventDefault();
    const words = box.value.trim();
    if (words === "") {
      return;
    }
    /** @type {ProductAsk} */
    const detail = { text: productQuestion(items[current], words, locale), taken: false };
    if (window.dispatchEvent(new CustomEvent(PRODUCT_ASK_EVENT, { cancelable: true, detail }))) {
      toast("error", t("products.openChat"));
    } else if (detail.taken) {
      dialog.close();
    }
  });

  const dialog = /** @type {HTMLDialogElement} */ (
    el("dialog", { class: "product-sheet", "aria-label": card.title }, el("div", { class: "product-sheet-panel" }, head, track, steps, ask))
  );

  function paint() {
    const product = items[current];
    quote.textContent = productQuote(product, locale).replace(/^> /gm, "");
    chip.replaceChildren(storeMark(product), el("span", { class: "product-store-name" }, product.store));
    for (const [at, dot] of Array.from(dots.children).entries()) {
      dot.toggleAttribute("data-on", at === current);
    }
    previous.toggleAttribute("disabled", current === 0);
    next.toggleAttribute("disabled", current === items.length - 1);
  }

  /** @param {number} to */
  function go(to) {
    const bounded = Math.max(0, Math.min(items.length - 1, to));
    track.scrollTo({ left: bounded * track.clientWidth, behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth" });
  }

  // The product in sight is the one the head, the share and the box are about; read once a frame while it scrolls.
  let reading = false;
  track.addEventListener("scroll", () => {
    if (reading) {
      return;
    }
    reading = true;
    requestAnimationFrame(() => {
      reading = false;
      const seen = track.clientWidth === 0 ? current : Math.round(track.scrollLeft / track.clientWidth);
      if (seen !== current && seen >= 0 && seen < items.length) {
        current = seen;
        paint();
      }
    });
  }, { passive: true });
  dialog.addEventListener("keydown", (event) => {
    if (event.target === box || event.defaultPrevented) {
      return;
    }
    if (event.key === "ArrowRight" || event.key === "ArrowLeft") {
      event.preventDefault();
      go(current + (event.key === "ArrowRight" ? 1 : -1));
    }
  });
  // A press on the dim around the panel closes it, as a sheet's does.
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog) {
      dialog.close();
    }
  });
  dialog.addEventListener("close", () => {
    dialog.remove();
    opener.focus({ preventScroll: true });
  }, { once: true });

  document.body.append(dialog);
  paint();
  dialog.showModal();
  track.scrollLeft = current * track.clientWidth;
  close.focus({ preventScroll: true });
  requestAnimationFrame(() => {
    dialog.dataset.openMs = (performance.now() - opened).toFixed(1);
  });
  return dialog;
}

/** The share sheet of the system where the browser has one, else the product's page copied. @param {Product} product */
function shareProduct(product) {
  const link = productLink(product.url);
  if (link === null) {
    return;
  }
  if (typeof navigator.share === "function") {
    navigator.share({ title: product.title, url: link }).catch((error) => {
      // The owner closed the system's sheet: nothing to tell.
      if (!(error instanceof DOMException && error.name === "AbortError")) {
        toast("error", t("products.shareFailed"));
      }
    });
    return;
  }
  attempt(async () => {
    await copyText(link);
    toast("ok", t("products.linkCopied"));
  });
}
