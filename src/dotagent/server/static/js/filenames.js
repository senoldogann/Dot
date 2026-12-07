// Which words of a message name a file (items 195, 832, 1077, 1088, 2671 and, for every file a chat names, 2781): pure
// rules, so they run under Node. prose.js draws what they find as buttons that show the file beside the conversation;
// tools.js lists the files a step names under its row. The daemon decides what it shows of a path (server/routes_files.py):
// this only says which words are one.

import { ANY_ADDRESS, linkMatches } from "./markdown.js";

/** The longest path taken for a file. */
const FILE_PATH_CHARS = 400;

// A file in the home folder as an agent names one it made or read: under ~ or /Users/<name>, to a name with a suffix,
// and no pattern for many files.
const FILE_PATH = /^(~|\/Users\/[^/\s]+)\/[^\n*?[\]{}$<>|]*[^/\s*?[\]{}$<>|]\.[A-Za-z0-9]{1,8}$/;
// A file an agent names by its name or the end of its path, as it names one it made (item 1077), which the daemon
// finds in the workspace: in code, of a suffix files have and code does not (`os.path` is no file); in words, a
// document's (`README.md`, `report.pdf`), a picture's, a video's or a sound's (`intro.mp4`, item 2671), not a name a
// text has for other things (`Node.js`, `example.com`).
const CODE_SUFFIXES =
  "md|markdown|html?|pdf|txt|csv|tsv|docx?|xlsx?|pptx?|json|ya?ml|toml|png|jpe?g|gif|webp|heic|svg|py|js|mjs|ts|tsx|jsx|css|sh|rs|go|swift|log|kt|java|cpp|sql|rb|xml|ini|plist|mp4|mov|m4v|webm|mkv|mp3|m4a|wav|aiff?|flac|ogg|aac";
const WORD_SUFFIXES = "md|markdown|html?|pdf|txt|csv|docx|xlsx|pptx|png|jpe?g|gif|webp|heic|mp4|mov|m4v|webm|mkv|mp3|m4a|wav|aiff?|flac|ogg|aac";
const NAMED_FILE = new RegExp(`^(?:[\\w-][\\w.-]*/)*[\\w-][\\w.-]*\\.(?:${CODE_SUFFIXES})$`, "i");
// A name with spaces in it (`Q3 report.pdf`) in code: a folder before it says it is a path (`notes/Q3 report.pdf`), else
// its first word is a capital or a digit, as a title's is, so that a command (`python main.py`) stays code.
const SPACED_NAME = new RegExp(
  `^(?:(?:[\\w-][\\w.-]*/)+[\\w-][\\w.-]*|[A-Z0-9][\\w.-]*)(?: [\\w.-]+)+\\.(?:${CODE_SUFFIXES}|${CODE_SUFFIXES.toUpperCase()})$`,
);
// A path from the home folder or the root may go through folders whose names have words of capitals after spaces, as
// the Mac's own do (`~/Library/Application Support/Dot/workspace/plan.md`): cut at the space it named no file (item
// 1088). A path of the workspace has no spaces. Without the `i` flag, which would take any word for a capital's: the
// suffix is written in either case instead.
const SPACED_FOLDER = "[\\w-][\\w.-]*(?: [A-Z][\\w.-]*)*/";
const FILE_WORD = new RegExp(
  `(?<![\\w./~@:-])((?:~?/(?:${SPACED_FOLDER})*|(?:[\\w-][\\w.-]*/)*)[\\w-][\\w.-]*\\.(?:${WORD_SUFFIXES}|${WORD_SUFFIXES.toUpperCase()}))(?![\\w/-])`,
  "g",
);
// A file the owner tagged with `#` in the composer's `#` picker: whatever its suffix, as the tag was picked from the files
// the chat changed. A tag with no folder in it must be of a suffix files have (`#v1.2` and `#node.js` are no files).
const TAGGED_FILE = new RegExp(`(?<![\\w/&])#((?:~?/(?:${SPACED_FOLDER})*|(?:[\\w-][\\w.-]*/)*)[\\w-][\\w.-]*\\.[A-Za-z][A-Za-z0-9]{0,7})(?![\\w/-])`, "g");
// A link whose address is a file, `[the report](~/Desktop/report.pdf)`, the address in angle brackets or not when it has
// spaces, is found by markdown.js's bounded scanner (`linkMatches` with `ANY_ADDRESS`), never by a pattern of its own
// that reads every `[` of a line to its `]` again (item 692, 2853).

/** Whether `value` (a code span's words, or a link's address) names a file: a path from the home folder, or a name or
 * a path of the workspace, of a suffix files have.
 * @param {string} value */
export function namesFile(value) {
  return value.length <= FILE_PATH_CHARS && (FILE_PATH.test(value) || NAMED_FILE.test(value) || SPACED_NAME.test(value));
}

/** The path a link's address names, or null when it names no file: its angle brackets and a `file://` taken off, its
 * percent escapes read (`My%20Notes.md`). Never a web address.
 * @param {string} address
 * @returns {string | null} */
export function linkedFile(address) {
  let path = address.trim();
  if (path.startsWith("<") && path.endsWith(">")) {
    path = path.slice(1, -1).trim();
  }
  if (/^https?:\/\//i.test(path)) {
    return null;
  }
  path = path.replace(/^file:\/\//i, "");
  try {
    path = decodeURIComponent(path);
  } catch {
    // An address with a stray `%` is read as it is written.
  }
  return namesFile(path) ? path : null;
}

/**
 * @typedef {{ index: number, length: number, path: string }} FileMatch where in a text a file is named, and its path
 */

/**
 * `second` added to `first`, every item of it that overlaps one of `first` left out, as one list in order, in one pass:
 * both lists are in order and none overlaps itself, so an item of `first` that ends before the next of `second` starts
 * touches no later one either (item 2853: a rescan of the growing list for every path took a time that grew with the
 * square of a long listing's length).
 * @template {FileMatch} A
 * @template {FileMatch} B
 * @param {A[]} first
 * @param {B[]} second
 * @returns {(A | B)[]}
 */
function mergedInOrder(first, second) {
  /** @type {(A | B)[]} */
  const merged = [];
  let next = 0;
  for (const item of second) {
    while (next < first.length && first[next].index + first[next].length <= item.index) {
      merged.push(first[next]);
      next += 1;
    }
    if (next < first.length && first[next].index < item.index + item.length) {
      continue;
    }
    merged.push(item);
  }
  while (next < first.length) {
    merged.push(first[next]);
    next += 1;
  }
  return merged;
}

/** The files `text` names in words, in order: a document, picture, video or sound by its name or path (`FILE_WORD`) and
 * a file tagged with `#`. A word the tag also holds is one file.
 * @param {string} text
 * @returns {FileMatch[]} */
export function fileWordMatches(text) {
  /** @type {FileMatch[]} */
  const tags = [];
  for (const match of text.matchAll(TAGGED_FILE)) {
    const path = match[1];
    if (path.length <= FILE_PATH_CHARS && (path.includes("/") || NAMED_FILE.test(path))) {
      tags.push({ index: match.index + 1, length: path.length, path });
    }
  }
  /** @type {FileMatch[]} */
  const words = [];
  for (const match of text.matchAll(FILE_WORD)) {
    const path = match[1];
    if (path.length <= FILE_PATH_CHARS) {
      words.push({ index: match.index, length: path.length, path });
    }
  }
  return mergedInOrder(tags, words);
}

/**
 * @typedef {{ type: "text", value: string } | { type: "file", path: string, label: string, written: string | null }} FilePart
 * a piece of words: plain, or a file with the words it shows (`label`) and, for a link, the markdown it was written as
 */

/** `text` cut into its plain words and the files it names: a link to a file by its label, a document or a tag by its
 * path. A text that names none is one plain piece. Pure.
 * @param {string} text
 * @returns {FilePart[]} */
export function fileParts(text) {
  /** @type {(FileMatch & { label: string, written: string | null })[]} */
  const links = [];
  for (const link of linkMatches(text, false, ANY_ADDRESS)) {
    const path = linkedFile(link.href);
    if (path !== null) {
      links.push({ index: link.index, length: link.text.length, path, label: link.words, written: link.text });
    }
  }
  const named = mergedInOrder(
    links,
    fileWordMatches(text).map((word) => ({ ...word, label: word.path, written: null })),
  );
  /** @type {FilePart[]} */
  const parts = [];
  let last = 0;
  for (const file of named) {
    if (file.index > last) {
      parts.push({ type: "text", value: text.slice(last, file.index) });
    }
    parts.push({ type: "file", path: file.path, label: file.label, written: file.written });
    last = file.index + file.length;
  }
  if (last < text.length || parts.length === 0) {
    parts.push({ type: "text", value: text.slice(last) });
  }
  return parts;
}

// A line of a tool's result that says it made a file: the words a recording, a download, an export or a screenshot is
// told with. A line of a listing or of a file read says no such thing, so its files are not a step's.
const MADE_LINE = /\b(?:saved|wrote|written|created|exported|downloaded|recorded|generated|rendered|stored|converted|output|path)\b/i;

/** The files a tool step names: the path it was given, for a tool that writes or reads one file (`argumentPath`), then
 * the files the lines of its result that say it made one name (`MADE_LINE`), each once, at most `most`. Pure.
 * @param {string | null} argumentPath
 * @param {string} resultText
 * @param {number} most
 * @returns {string[]} */
export function stepFiles(argumentPath, resultText, most) {
  const paths = new Set();
  if (argumentPath !== null && argumentPath.trim() !== "" && argumentPath.length <= FILE_PATH_CHARS) {
    paths.add(argumentPath.trim());
  }
  for (const line of resultText.split("\n")) {
    if (MADE_LINE.test(line)) {
      for (const word of fileWordMatches(line)) {
        paths.add(word.path);
      }
    }
  }
  return [...paths].slice(0, most);
}
