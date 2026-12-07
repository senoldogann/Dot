// The chats of the bot a chat is with (item 2722): a phone's Chats segment over the composer (dockbar.js) says how many
// of them work, wait for the owner or are unread, and opens them in a sheet (docksheet.js), each a row with the bot's
// face, the chat's title, the bot's name and how the chat stands; a tap shows that chat in place. The chats are
// `GET /threads/view`, read again when a run of any chat starts or ends, one asks the owner something or an answer comes
// back, and as the page comes back; a chat with no other chat of its bot has no segment. The phone app's sheet says the
// same words (DotNext's `BotChatsSheet`). The words are botchatwords.js.

import { botChatRows, otherChatsAttention, standWords } from "./botchatwords.js";
import { api, unreachable } from "./api.js";
import { debounce, el } from "./dom.js";
import { goTo } from "./hop.js";
import { t } from "./i18n.js";
import { onLifecycle, onLiveRead } from "./state.js";
import { icon } from "./icons.js";
import { toastError } from "./ui.js";

// The chats read: as many as the sidebar reads (sidebar.js LIST_LIMIT).
const READ_LIMIT = 200;
const READ_AGAIN_MS = 400;
const RELOAD_KINDS = new Set(["run_queued", "run_started", "run_finished", "approval_requested", "approval_decided", "takeover", "handback", "chat_rewound", "chat_titled"]);

/**
 * The chats of the bot the chat `threadId` is with. `face()` is a new face of that bot, `name` its name (a team's, for a
 * team's chat). Returns `rows()` (the chats listed now, `[]` before a read), `total()` and `attention()` (what the segment
 * says), `content()` (the sheet's rows), `refresh()` and `dispose()`. `onChange()` hears of every read that changed
 * what the chats say.
 * @param {{ threadId: string, name: string, face: () => Node, onChange: () => void }} options
 */
export function watchBotChats({ threadId, name, face, onChange }) {
  /** @type {import("./botchatwords.js").BotChatRow[]} */
  let rows = [];
  let told = false;
  let left = false;
  // The newest read paints: the first live's read may answer before the one the page took as it opened.
  let reads = 0;

  async function load() {
    const mine = ++reads;
    try {
      const view = await api.get(`/threads/view?limit=${READ_LIMIT}`);
      if (left || mine !== reads) {
        return;
      }
      told = false;
      const next = botChatRows(view.threads, threadId);
      if (JSON.stringify(next) !== JSON.stringify(rows)) {
        rows = next;
        onChange();
      }
    } catch (error) {
      // A link that is down keeps the rows, which the stream's return reads again; anything else is told once.
      if (left || mine !== reads) {
        return;
      }
      if (!unreachable(error) && !told) {
        told = true;
        toastError(error);
      }
    }
  }

  /** @param {import("./botchatwords.js").BotChatRow} chat */
  function row(chat) {
    const stand = standWords(chat.stand);
    const words = [chat.title, name, stand].filter((part) => part !== null).join(", ");
    return el(
      "li",
      { class: "dock-chat-item" },
      el(
        "button",
        {
          class: "dock-chat",
          type: "button",
          "data-chat": chat.id,
          "data-stand": chat.stand,
          "aria-label": words,
          "aria-current": chat.current ? "true" : null,
          onclick: () => {
            if (!chat.current) {
              goTo(`#/runs/${chat.runId}`);
            }
          },
        },
        el("span", { class: "dock-chat-face", "aria-hidden": "true" }, face()),
        el(
          "span",
          { class: "dock-chat-text" },
          el("span", { class: "dock-chat-title" }, chat.title),
          el("span", { class: "dock-chat-line" }, name, stand === null ? null : el("span", { class: "dock-chat-stand" }, ` · ${stand}`)),
        ),
        chat.current ? el("span", { class: "dock-chat-here", "aria-hidden": "true" }, icon("check")) : null,
      ),
    );
  }

  const readAgain = debounce(() => load(), READ_AGAIN_MS);
  const stopLifecycle = onLifecycle((event) => {
    if (RELOAD_KINDS.has(event.kind)) {
      readAgain();
    }
  });
  // The list is read again each time the stream is live, so that a chat started before this page followed it is listed.
  const stopLive = onLiveRead(load);
  load();

  return {
    rows: () => rows,
    total: () => rows.length,
    attention: () => otherChatsAttention(rows),
    content: () => [el("ul", { class: "dock-chats", "aria-label": t("dock.chats") }, ...rows.map(row))],
    refresh: load,
    dispose: () => {
      left = true;
      stopLifecycle();
      stopLive();
    },
  };
}
