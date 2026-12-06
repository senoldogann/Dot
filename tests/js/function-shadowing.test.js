import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { copyFileSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

const biome = fileURLToPath(new URL("../../node_modules/@biomejs/biome/bin/biome", import.meta.url));
const config = new URL("../../biome.json", import.meta.url);

test("the web UI lint rejects shadowing local and imported helpers even if el returns any", (t) => {
  const cwd = mkdtempSync(join(tmpdir(), "dot-ui-shadowing-"));
  t.after(() => rmSync(cwd, { force: true, recursive: true }));
  copyFileSync(config, join(cwd, "biome.json"));
  const dir = "src/dotagent/server/static/js/views";
  mkdirSync(join(cwd, dir), { recursive: true });
  const path = join(dir, "run.js");
  writeFileSync(join(cwd, dir, "words.js"), 'export function importedWords() { return "resume"; }\n');
  const moduleWith = (body) => `
import { importedWords } from "./words.js";

/** @returns {any} */
function el() { return {}; }

function resumeWords() { return importedWords(); }

export function showRun() {
${body}
}
`;

  function lint(code) {
    writeFileSync(join(cwd, path), code);
    const result = spawnSync(process.execPath, [biome, "lint", "--colors=off", "--vcs-enabled=false", path], { cwd, encoding: "utf8" });
    assert.ifError(result.error);
    return result;
  }

  const shadowed = lint(moduleWith("  const resumeWords = el();\n  const importedWords = el();\n  return [resumeWords(), importedWords()];"));
  assert.equal(shadowed.status, 1, shadowed.stderr);
  assert.equal((shadowed.stderr.match(/lint\/suspicious\/noShadow/g) ?? []).length, 2, shadowed.stderr);

  const clear = lint(moduleWith("  const resumeNode = el();\n  return [resumeNode, resumeWords(), importedWords()];"));
  assert.equal(clear.status, 0, clear.stderr);
});
