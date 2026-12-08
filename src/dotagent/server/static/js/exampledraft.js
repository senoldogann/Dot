// Try on a skill (item 2863): the draft of a new chat's message box once a skill's example is put in it. What the owner had
// already typed there stays, with the example under it; an example already in the box is not added again.

/**
 * @param {{ text: string, files: unknown[], picks?: unknown } | null} existing the box's kept draft, or null for none
 * @param {string} example the skill's example prompt
 * @returns {{ text: string, files: unknown[], picks?: unknown }}
 */
export function draftWithExample(existing, example) {
  const kept = existing ?? { text: "", files: [] };
  if (kept.text.trim() === "") {
    return { ...kept, text: example };
  }
  return kept.text.includes(example) ? kept : { ...kept, text: `${kept.text.trimEnd()}\n\n${example}` };
}
