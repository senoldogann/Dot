// A message for a chat whose run works (items 898, 1233 and 1245): the agent page's box and the home's send
// it as one sent in that chat goes. Its own module, so that the home does not load the agents' pages to send.

import { api } from "./api.js";
import { toast } from "./ui.js";
import { t } from "./i18n.js";

/**
 * Send `text` to the run at work of `where` (items 898 and 1245), as a message in its chat goes: it steers the run (item
 * 2772). Whether there was such a run: none, and the caller starts one.
 * @param {{ where: { threadId: string | null, working: string | null }, text: string, frame: any, keys: any, ctx: { steered?: (runId: string, text: string) => void } }} options
 */
export async function sendToWork({ where, text, frame, keys, ctx }) {
  if (where.working === null) {
    return false;
  }
  // A steer joins the run under way, which keeps what it has (item 259): picks wait for a new task, and say so.
  if (frame.picks.count() > 0) {
    toast("ok", t("sendwork.sentToTheTaskUnder"));
  }
  const steer = { text, attachments: frame.attachments.ids() };
  await api.post(`/runs/${encodeURIComponent(where.working)}/steer`, { ...steer, key: keys.of("steer", where.working, steer) });
  keys.sent();
  frame.clear();
  ctx.steered?.(where.working, text);
  return true;
}
