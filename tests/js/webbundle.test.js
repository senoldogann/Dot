import assert from "node:assert/strict";
import test from "node:test";

import { buildWeb } from "../../scripts/build-web.mjs";

test("the built home has few startup files and keeps the larger pages out of that graph", async () => {
  const { entry, files, index, initial, outputs } = await buildWeb();
  assert.match(index, /<meta name="dot-pages" content="">/);
  const links = [...index.matchAll(/(?:src|href)="\/bundle\/([^"]+)"/g)].map((match) => match[1]);
  assert.equal(links.length, initial.size + 1); // The ES module graph and the classic pre-paint script.
  assert.ok(links.length + 1 <= 10, links.toString()); // One more request for the selected language.
  for (const name of links) assert.ok(files.has(name), name);

  const first = new Set([...initial].flatMap((path) => Object.keys(outputs[path].inputs)));
  assert.ok(files.size > initial.size + 1, entry);
  for (const path of ["views/run.js", "views/settings.js", "views/agents.js", "talk.js", "filepanel.js", "chatcardchart.js", "codeview.js"]) {
    assert.ok([...Object.values(outputs)].some((file) => file.inputs[`src/dotagent/server/static/js/${path}`]), path);
    assert.ok(!first.has(`src/dotagent/server/static/js/${path}`), path);
  }
  assert.ok(first.has("src/dotagent/server/static/js/character/character.js")); // The home draws a face without waiting.
});
