// Turns the text an agent or the owner wrote into DOM nodes. Everything goes in as text nodes; only http(s) links
// become anchors, and the path of a file in code a button that shows the file beside the conversation (item 195). A
// heading is drawn one level down and keeps the level it was written at in `data-level`, for a copy (item 206).

import { table as tableMarkdown } from "./clipboard.js";
import { codeBlock } from "./codeblock.js";
import { copyButton } from "./copybutton.js";
import { el, requestFile } from "./dom.js";
import { fileParts, namesFile } from "./filenames.js";
import { t } from "./i18n.js";
import { pillFromPart } from "./linkpill.js";
import { parseBlocks } from "./markdown.js";
import { markContent } from "./marks.js";
import { SERVICES } from "./services.js";

/** A file's path as a chip of its name (item 832): the whole path in its title and for a screen reader, and in a copy
 * of the message, which takes the text it was written in. */
function codeNode(value) {
  if (!namesFile(value)) {
    return el("code", null, value);
  }
  const name = value.slice(value.lastIndexOf("/") + 1);
  return el(
    "button",
    {
      class: "code-path",
      type: "button",
      title: t("prose.showTheFileValue", { value }),
      "aria-label": t("prose.showTheFileValue2", { value }),
      dataset: { path: value },
      onclick: (event) => requestFile(event.currentTarget),
    },
    el("code", null, name),
  );
}

/** The words `text` with the files they name (`fileParts`: a document, a picture, a video or a sound by its name, a file
 * tagged with `#`, a link whose address is a file) as buttons that show them beside the conversation, in the words' own
 * look but underlined (item 1077); a copy of the message takes them as the words they were written as. */
function fileWords(text) {
  const parts = fileParts(text);
  if (parts.length === 1 && parts[0].type === "text") {
    return text;
  }
  return parts.map((part) =>
    part.type === "text"
      ? part.value
      : el(
          "button",
          {
            class: "file-word",
            type: "button",
            title: t("prose.showTheFileValue", { value: part.path }),
            dataset: part.written === null ? { path: part.path } : { path: part.path, written: part.written },
            onclick: (event) => requestFile(event.currentTarget),
          },
          part.label,
        ),
  );
}

/** A link in a message: its short label as plain text in a link's colour, no icon, no frame and no fill. A click opens
 * a new window (`target`), which the desktop shell hands to the browser. A label that is shorter than the words the
 * link was written with (an address named by its site, long words cut) keeps them in `data-words`, so that a copy of the
 * conversation gives back what was written. */
function linkNode(part) {
  const pill = pillFromPart(part);
  const dataset = { host: pill.host };
  if (pill.label !== part.value) {
    dataset.words = part.value;
  }
  if (pill.service !== null) {
    // An account's page on a service Dot knows (the owner's look of 2026-11-28): the service's mark before the handle
    // or the words, inline; only the address the agent wrote says so, never a name in the words.
    dataset.service = pill.service;
    const mark = el("span", { class: "service-link-mark", "aria-hidden": "true" }, markContent({ logo: SERVICES[pill.service].logo, glyph: null }));
    // The mark is glued to the first word, which a line never breaks from; the words after it wrap as any link's do.
    const space = pill.label.search(/\s/);
    const first = space === -1 ? pill.label : pill.label.slice(0, space);
    const rest = space === -1 ? "" : pill.label.slice(space);
    return el("a", { class: "msg-link service-link", href: pill.href, target: pill.target, rel: pill.rel, title: pill.href, dataset }, el("span", { class: "service-link-lead" }, mark, first), rest);
  }
  return el("a", { class: "msg-link", href: pill.href, target: pill.target, rel: pill.rel, title: pill.href, dataset }, pill.label);
}

function inlineNode(part) {
  switch (part.type) {
    case "code":
      return codeNode(part.value);
    case "bold":
      return el("strong", null, fileWords(part.value));
    case "italic":
      return el("em", null, fileWords(part.value));
    case "strike":
      return el("del", null, fileWords(part.value));
    case "break":
      return el("br");
    case "link":
      return linkNode(part);
    case "text":
      return fileWords(part.value);
    default:
      return part.value;
  }
}

function inlineNodes(parts) {
  // A piece of a bold that code cut in pieces (markdown.js, item 778) is drawn bold, code and all.
  return parts.map((part) => (part.strong ? el("strong", null, inlineNode(part)) : inlineNode(part)));
}

// A column that is aligned says so by a class, as the page's content security policy allows no style of its own.
function cellRow(tag, cells, aligns) {
  return el(
    "tr",
    null,
    cells.map((cell, column) => el(tag, { class: aligns[column] === null || aligns[column] === undefined ? null : `align-${aligns[column]}` }, inlineNodes(cell))),
  );
}

// One item of a list: its words, a box when it is a task, and the blocks under it (a list inside it, code, more words).
function itemNode(item) {
  const task =
    item.checked === null
      ? null
      : el("input", { class: "task-box", type: "checkbox", checked: item.checked, disabled: true, "aria-label": item.checked ? t("prose.done") : t("prose.notDone") });
  return el("li", { class: task === null ? null : "task" }, task, inlineNodes(item.inline), item.blocks.map(blockNode));
}

/** The node of one block that `parseBlocks` read, as `prose` draws it in its `div.prose`. */
export function blockNode(block) {
  switch (block.type) {
    case "code":
      // A block of code is a box with its head (item 537): the language it was written for, a switch that wraps its long
      // lines and a copy of it, as it was written, not as drawn (item 439).
      return codeBlock({ text: block.text, label: block.title || block.language || "text", language: block.language, className: "prose-code" });
    case "heading":
      return el(`h${Math.min(block.level + 1, 4)}`, { dataset: { level: String(block.level) } }, inlineNodes(block.inline));
    case "list":
      return el(block.ordered ? "ol" : "ul", { start: block.ordered && block.start !== 1 ? String(block.start) : null }, block.items.map(itemNode));
    case "table": {
      const table = el(
        "table",
        null,
        el("thead", null, cellRow("th", block.header, block.aligns)),
        el("tbody", null, block.rows.map((row) => cellRow("td", row, block.aligns))),
      );
      // A table is a box (item 537) with a copy of itself as markdown a press away (item 403), at its top right corner
      // over the head row rather than on a bar that only said "table" (item 1186); the table scrolls sideways under it.
      return el(
        "div",
        { class: "prose-table" },
        el("div", { class: "code-head" }, copyButton(() => tableMarkdown(table), t("code.copyTable"))),
        el("div", { class: "prose-table-scroll" }, table),
      );
    }
    case "quote":
      return el("blockquote", null, block.blocks.map(blockNode));
    case "rule":
      return el("hr");
    default:
      return el("p", { class: "para" }, inlineNodes(block.inline));
  }
}

/** A `div.prose` holding the rendered text. */
export function prose(text) {
  return el("div", { class: "prose" }, parseBlocks(text).map(blockNode));
}
