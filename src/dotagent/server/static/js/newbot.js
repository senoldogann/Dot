// A new agent from the sidebar's "+" (item 1259): its face, its name, what it should do and its instructions, and then
// its conversation, where the first message to it goes. The instructions are written by the bot instructions writer
// (item 2150) with Write instructions, or on Create when the box is empty, and shown to be read and edited before a
// second Create saves the bot. What else an agent has (its model, its actions) starts at the defaults and is set on
// its page later, with Edit. At its foot, the way to the ready-made bots (item 2327), as the phone's New bot has it: the
// link leaves the dialog, which closes as the address changes.

import { api } from "./api.js";
import { instructionsWriter } from "./botwriter.js";
import { el } from "./dom.js";
import { fallbackLook, rememberLook } from "./actors.js";
import { t } from "./i18n.js";
import { icon } from "./icons.js";
import { READY_BOTS_HREF } from "./sidebotwords.js";
import { lookPicker } from "./lookpicker.js";
import { field } from "./panels.js";
import { formDialog } from "./ui.js";

/**
 * Show the dialog of a new agent; once it is made, open its page, whose box talks to it. `prefill` fills its name and
 * what it should do (a one-job bot of Describe what you need, item 2684); null opens it empty.
 * @param {{ name: string, brief: string } | null} prefill
 */
export function openNewBot(prefill) {
  const look = lookPicker({ look: fallbackLook("new-bot"), uid: "new-bot" });
  const name = el("input", {
    class: "input new-bot-name",
    type: "text",
    maxlength: "60",
    autocomplete: "off",
    placeholder: t("newBot.namePlaceholder"),
    "aria-label": t("newBot.name"),
  });
  name.value = prefill?.name ?? "";
  // The name stands under the face, over the shapes.
  look.element.firstElementChild?.after(name);
  const brief = el("textarea", {
    class: "textarea new-bot-brief",
    rows: "3",
    maxlength: "4000",
    placeholder: t("newBot.doesPlaceholder"),
    "aria-label": t("newBot.does"),
  });
  brief.value = prefill?.brief ?? "";
  const instructions = el("textarea", {
    class: "textarea new-bot-instructions",
    rows: "8",
    placeholder: t("newBot.instructionsPlaceholder"),
    "aria-label": t("newBot.instructions"),
  });
  // A bot made here has every action, so the writer is shown them all.
  const writer = instructionsWriter({
    textarea: instructions,
    source: () => ({ name: name.value.trim(), role: "", brief: brief.value.trim(), tools: null }),
    ready: () => name.value.trim() !== "",
  });
  name.addEventListener("input", writer.paint);
  const instructionsField = field(t("newBot.instructions"), instructions, "");
  instructionsField.append(el("div", { class: "bot-writer-row" }, writer.button), writer.note);
  const form = formDialog({
    title: t("newBot.title"),
    body: [el("div", { class: "new-bot" }, look.element), field(t("newBot.does"), brief, ""), instructionsField],
    submitLabel: t("newBot.create"),
    leading: [el("a", { class: "btn ghost new-bot-templates", href: READY_BOTS_HREF }, icon("layers"), el("span", { class: "label" }, t("newBot.fromTemplate")))],
    valid: () => name.value.trim() !== "" && !writer.writing(),
    submitOnEnter: true,
    size: "narrow",
    onSubmit: async () => {
      // Instructions left empty are written first and shown; the next Create saves them as the owner left them.
      if (writer.writing()) {
        return false;
      }
      if (instructions.value.trim() === "") {
        await writer.write();
        instructions.focus();
        return false;
      }
      const saved = await api.post("/agents", {
        name: name.value.trim(),
        // The first line of what it should do, as the iPhone's new bot names its role.
        role: (brief.value.trim().split("\n")[0] ?? "").slice(0, 120),
        instructions: instructions.value.trim(),
        model: "",
        effort: null,
        approvals: null,
        // Every action, as the editor's All actions says it.
        tools: null,
        look: look.value(),
      });
      rememberLook(saved.id, saved.look);
      location.hash = `#/agents/${saved.id}`;
    },
  });
  // The preview moves until it is let go, as the agent editor's is.
  void form.closed.then(() => look.dispose());
  return form;
}
