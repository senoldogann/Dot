// The rules of Settings › Appearance (item 1067), which boot.js paints the first paint with and appearance/settings.js
// every choice after it: run as the page runs them, a classic script, on a page element that records what is put on it.

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { runInNewContext } from "node:vm";

const SOURCE = readFileSync(new URL("../../src/dotagent/server/static/js/appearance/rules.js", import.meta.url), "utf8");

/** The rules as a window of `phone` width loads them. */
function load(phone) {
  const context = { window: { matchMedia: () => ({ matches: phone }) } };
  context.globalThis = context;
  runInNewContext(SOURCE, context);
  return context.DOT_APPEARANCE;
}

/** A page element that keeps its tokens and attributes. */
function element() {
  const tokens = new Map();
  const flags = new Map();
  return {
    tokens,
    flags,
    style: { setProperty: (name, value) => tokens.set(name, value), removeProperty: (name) => tokens.delete(name) },
    setAttribute: (name, value) => flags.set(name, value),
    removeAttribute: (name) => flags.delete(name),
  };
}

const kept = (values) => (key) => values[key] ?? null;

test("nothing kept puts nothing on the page", () => {
  const root = element();
  load(false).paintAll(kept({}), root);
  assert.equal(root.tokens.size, 0);
  assert.equal(root.flags.size, 0);
});

test("each kept value is put on the page as its token or its attribute", () => {
  const root = element();
  load(false).paintAll(
    kept({
      "dot.contrast": "150",
      "dot.chatWidth": "wide",
      "dot.sizeInterface": "16",
      "dot.weightInterface": "300",
      "dot.fontCode": "menlo",
      "dot.fontInterface": "IBM Plex Sans, Avenir",
      "dot.smoothing": "off",
      "dot.wrapCode": "on",
    }),
    root,
  );
  assert.equal(root.flags.get("data-contrast"), "");
  assert.equal(root.tokens.get("--contrast-boost"), "50%");
  assert.equal(root.flags.get("data-chat-width"), "wide");
  assert.equal(root.tokens.get("--type-scale"), String(16 / 14));
  assert.equal(root.tokens.get("--weight-text"), "300");
  assert.equal(root.tokens.get("--mono"), "var(--family-menlo)");
  assert.equal(root.tokens.get("--font"), '"IBM Plex Sans", Avenir, var(--family-system)');
  assert.equal(root.flags.get("data-smoothing"), "off");
  assert.equal(root.flags.get("data-wrap-code"), "");
});

test("what a rule would not keep reads as nothing kept", () => {
  const root = element();
  load(false).paintAll(kept({ "dot.contrast": "37", "dot.fontInterface": "Plex; } body {", "dot.weightCode": "450" }), root);
  assert.equal(root.tokens.size, 0);
  assert.equal(root.flags.size, 0);
});

test("what a browser kept before every face offered the same families reads as what it is now", () => {
  const { rules } = load(false);
  assert.equal(rules.answerFont.parse("theme"), "");
  assert.equal(rules.answerFont.parse("interface"), "interface");
  assert.equal(rules.composerFont.parse("mono"), "mono");
  // A key every object has is no value kept before (the pre-push review of item 1062).
  assert.equal(rules.answerFont.parse("constructor"), "constructor");
  assert.equal(rules.interfaceFont.parse("interface"), "interface");
});

test("a size of the answers kept stays when the interface's brings their default to it", () => {
  const { rules, paintAll } = load(false);
  const read = kept({ "dot.sizeInterface": "17", "dot.sizeAnswers": "19" });
  // A message's 16 × 17 / 14 is 19.43, 19 rounded: the default is the size kept, which is painted all the same.
  assert.equal(rules.answerSize.initial(read), 19);
  const root = element();
  paintAll(read, root);
  assert.equal(root.tokens.get("--answer-size"), "19px");
});

test("a phone's own body and message are 16 px", () => {
  const { rules } = load(true);
  assert.equal(rules.interfaceSize.initial(kept({})), 16);
  assert.equal(rules.answerSize.initial(kept({})), 16);
  assert.equal(rules.interfaceSize.parse("12"), 12);
  assert.equal(load(false).rules.interfaceSize.parse("12"), null);
});

test("the sidebar and the details panel each keep a family and a size, and follow the interface's until set", () => {
  const { rules, paintAll } = load(false);
  const root = element();
  paintAll(kept({}), root);
  // Nothing kept: nothing painted, so that both read the interface's.
  assert.equal(root.tokens.size, 0);
  assert.equal(rules.sidebarSize.initial(kept({})), 14);
  assert.equal(rules.detailsSize.initial(kept({ "dot.sizeInterface": "16" })), 16);
  paintAll(
    kept({ "dot.sizeSidebar": "16", "dot.fontSidebar": "serif", "dot.sizeDetails": "12", "dot.fontDetails": "IBM Plex Sans" }),
    root,
  );
  // A size is kept as the scale the area's type tokens are declared from, as the interface's is.
  assert.equal(root.tokens.get("--sidebar-scale"), String(16 / 14));
  assert.equal(root.tokens.get("--sidebar-font"), "var(--family-serif)");
  assert.equal(root.tokens.get("--details-scale"), String(12 / 14));
  assert.equal(root.tokens.get("--details-font"), '"IBM Plex Sans", var(--font)');
  // The area's own size stays when the interface's moves, as the answers' does.
  const later = element();
  paintAll(kept({ "dot.sizeInterface": "17", "dot.sizeSidebar": "14" }), later);
  assert.equal(later.tokens.get("--sidebar-scale"), "1");
});

test("what the sidebar's and the details panel's rules would not keep reads as nothing kept", () => {
  const { rules } = load(false);
  assert.equal(rules.sidebarSize.parse("11"), null);
  assert.equal(rules.sidebarSize.parse("21"), null);
  assert.equal(rules.detailsSize.parse("12.5"), null);
  assert.equal(rules.detailsSize.parse("20"), 20);
  assert.equal(rules.sidebarFont.parse("Plex; } body {"), null);
  assert.equal(rules.detailsFont.parse("mono"), "mono");
  // The phone's own body is the area's default there.
  assert.equal(load(true).rules.sidebarSize.initial(kept({})), 16);
});

test("the message box follows the message's size until a size is kept", () => {
  const { rules, paintAll } = load(false);
  assert.equal(rules.composerSize.initial(kept({})), 16);
  assert.equal(rules.composerSize.initial(kept({ "dot.sizeInterface": "17" })), 19);
  const root = element();
  paintAll(kept({}), root);
  assert.equal(root.tokens.has("--composer-size"), false);
  paintAll(kept({ "dot.sizeComposer": "16" }), root);
  assert.equal(root.tokens.get("--composer-size"), "16px");
});

test("the message box follows the effective answers' size, kept or not, until it has a size of its own (item 2836)", () => {
  const { rules, paintAll } = load(false);
  // The answers' size kept: the box is that size, nothing of its own kept or painted.
  assert.equal(rules.composerSize.initial(kept({ "dot.sizeAnswers": "20" })), 20);
  // Kept over the interface's own default: the kept size wins over what the interface would give.
  assert.equal(rules.composerSize.initial(kept({ "dot.sizeInterface": "17", "dot.sizeAnswers": "13" })), 13);
  // The answers' size not kept: the interface's scaled one, as before.
  assert.equal(rules.composerSize.initial(kept({ "dot.sizeInterface": "17" })), 19);
  // An answers' size the box could not show before (the answers go to 24 px) is one it now can.
  assert.equal(rules.composerSize.initial(kept({ "dot.sizeAnswers": "24" })), 24);
  assert.equal(rules.composerSize.parse("24"), 24);
  assert.equal(rules.composerSize.parse("25"), null);
  const root = element();
  paintAll(kept({ "dot.sizeAnswers": "20" }), root);
  assert.equal(root.tokens.get("--answer-size"), "20px");
  assert.equal(root.tokens.has("--composer-size"), false, "the box takes --answer-size from the stylesheet");
  // An explicit size of the box stays, whatever the answers' size is.
  paintAll(kept({ "dot.sizeAnswers": "20", "dot.sizeComposer": "15" }), root);
  assert.equal(root.tokens.get("--composer-size"), "15px");
  assert.equal(root.tokens.get("--answer-size"), "20px");
});

test("the stylesheet's message box size is the answers' size, the one the rules paint", () => {
  const css = readFileSync(new URL("../../src/dotagent/server/static/css/app.css", import.meta.url), "utf8");
  assert.match(css, /--composer-size: var\(--answer-size\);/);
});
