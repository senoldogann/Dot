// The daemon chooses the cards; these are fixed, localised drafts. Unknown cards from a newer daemon do not render.
import { el } from "./dom.js";
import { icon } from "./icons.js";
import { t } from "./i18n.js";
import { refreshPalette } from "./palette.js";

const marks = Object.freeze({ mail: "mail", calendar: "calendar", downloads: "list", cartoon: "image", week: "listOrdered", draft: "pencil", ideas: "sparkles", explain: "message" });
/** @typedef {keyof typeof marks} Starter */
/** @type {Starter[]} */
const plain = ["week", "draft", "ideas", "explain"];

/** @param {string} id @returns {id is Starter} */
function isStarter(id) { return Object.hasOwn(marks, id); }

/** @param {readonly string[] | undefined} deck @param {boolean} light @returns {Starter[]} */
export function starterCards(deck, light) {
  const known = (deck ?? plain).filter(isStarter).filter((id) => !light || plain.includes(id));
  return [...new Set([...known, ...plain])].slice(0, 6);
}

/**
 * @param {ReturnType<typeof import("./composer.js").composerFrame>} frame
 * @param {() => { bot: string | null, empty: boolean, light: boolean }} context
 */
export function chatStarterList(frame, context) {
  const list = el("div", { class: "chat-starter-list" });
  const element = el("section", { class: "chat-starters", "aria-label": t("chatStarters.title"), hidden: true },
    el("h2", {}, t("chatStarters.title")), list);
  let decks;
  let painted = "";
  let disposed = false;
  function paint() {
    const { bot, empty, light } = context();
    element.hidden = !empty || frame.textarea.value.trim() !== "" || frame.attachments.count() !== 0 || frame.picks.count() !== 0;
    const cards = starterCards(bot === null ? undefined : decks?.[bot], light);
    const signature = cards.join(",");
    if (signature !== painted) {
      painted = signature;
      list.replaceChildren(...cards.map((id) =>
        el("button", { class: "chat-starter", type: "button", "data-starter": id, onclick: () => frame.fill(t(`chatStarters.${id}.prompt`)) },
          icon(marks[id]), el("span", {}, t(`chatStarters.${id}.label`))),
      ));
    }
  }
  const stop = frame.watchText(paint);
  void refreshPalette().then((palette) => {
    if (!disposed) {
      decks = palette.chat_starters;
      paint();
    }
  }).catch((error) => console.warn("chat suggestions could not read the composer lists", error));
  return { element, paint, dispose: () => { disposed = true; stop(); } };
}
