// The order of the side panel's sections and which of them it shows (item 2173), per viewer: what the viewer chose,
// read against the sections the page has now. Pure, so it runs under Node (tests/js/panelorder.test.js); inspector.js
// keeps the choice in the browser's storage.

/**
 * A section of the panel as the page defines it: its id and whether a viewer who chose nothing sees it.
 * @typedef {{ id: string, shownAtFirst: boolean }} SectionDefault
 */

/**
 * A section as the viewer has it: its id and whether it is shown.
 * @typedef {{ id: string, shown: boolean }} SectionChoice
 */

/** The sections as a viewer who chose nothing has them.
 * @param {SectionDefault[]} defaults
 * @returns {SectionChoice[]} */
export function defaultChoices(defaults) {
  return defaults.map((section) => ({ id: section.id, shown: section.shownAtFirst }));
}

/**
 * The choice kept as `text` (the stored JSON), or null when it is none or not a list of `{ id, shown }`.
 * @param {string | null} text
 * @returns {SectionChoice[] | null}
 */
export function parseChoices(text) {
  if (text === null) {
    return null;
  }
  let value;
  try {
    value = JSON.parse(text);
  } catch {
    return null;
  }
  if (!Array.isArray(value)) {
    return null;
  }
  /** @type {SectionChoice[]} */
  const choices = [];
  for (const item of value) {
    if (item === null || typeof item !== "object" || typeof item.id !== "string" || typeof item.shown !== "boolean") {
      return null;
    }
    choices.push({ id: item.id, shown: item.shown });
  }
  return choices;
}

/**
 * The sections of `defaults` in the viewer's order and with their choice of what shows (`saved`, or null for none). A
 * section the viewer's choice does not know (one the page gained since) comes in where the page puts it, after the
 * section before it there, as the page shows it at first; one the page no longer has is left out.
 * @param {SectionDefault[]} defaults
 * @param {SectionChoice[] | null} saved
 * @returns {SectionChoice[]}
 */
export function arrangeSections(defaults, saved) {
  if (saved === null) {
    return defaultChoices(defaults);
  }
  const known = new Set(defaults.map((section) => section.id));
  const seen = new Set();
  /** @type {SectionChoice[]} */
  const arranged = [];
  for (const choice of saved) {
    if (known.has(choice.id) && !seen.has(choice.id)) {
      seen.add(choice.id);
      arranged.push({ id: choice.id, shown: choice.shown });
    }
  }
  defaults.forEach((section, index) => {
    if (seen.has(section.id)) {
      return;
    }
    const before = index === 0 ? -1 : arranged.findIndex((choice) => choice.id === defaults[index - 1].id);
    arranged.splice(before + 1, 0, { id: section.id, shown: section.shownAtFirst });
    seen.add(section.id);
  });
  return arranged;
}

/**
 * `choices` with the section `id` shown or not.
 * @param {SectionChoice[]} choices
 * @param {string} id
 * @param {boolean} shown
 * @returns {SectionChoice[]}
 */
export function withShown(choices, id, shown) {
  return choices.map((choice) => (choice.id === id ? { id, shown } : choice));
}

/**
 * The list a viewer `edited`, with each section of `all` it did not hold (one the panel left out, as developer mode
 * does, item 3020) back at its place and with its choice: what the viewer could not see is kept as it was.
 * @param {SectionChoice[]} edited
 * @param {SectionChoice[]} all
 * @returns {SectionChoice[]}
 */
export function withLeftOut(edited, all) {
  const held = new Set(edited.map((choice) => choice.id));
  const rest = [...edited];
  /** @type {SectionChoice[]} */
  const merged = [];
  for (const choice of all) {
    if (!held.has(choice.id)) {
      merged.push(choice);
    } else {
      const next = rest.shift();
      if (next !== undefined) {
        merged.push(next);
      }
    }
  }
  return [...merged, ...rest];
}

/**
 * `choices` with the section `id` moved to stand before the section `beforeId`, or last when `beforeId` is null.
 * @param {SectionChoice[]} choices
 * @param {string} id
 * @param {string | null} beforeId
 * @returns {SectionChoice[]}
 */
export function withMoved(choices, id, beforeId) {
  const moving = choices.find((choice) => choice.id === id);
  if (moving === undefined || id === beforeId) {
    return choices;
  }
  const rest = choices.filter((choice) => choice.id !== id);
  const at = beforeId === null ? rest.length : rest.findIndex((choice) => choice.id === beforeId);
  return [...rest.slice(0, at === -1 ? rest.length : at), moving, ...rest.slice(at === -1 ? rest.length : at)];
}

/**
 * Where a section dragged to `centre` (its middle, in the list's own coordinates) lands among the other shown sections,
 * each `{ id, middle }` in their order: the id of the section it lands before, or null for after the last.
 * @param {{ id: string, middle: number }[]} others
 * @param {number} centre
 * @returns {string | null}
 */
export function dropBefore(others, centre) {
  const next = others.find((section) => centre < section.middle);
  return next === undefined ? null : next.id;
}
