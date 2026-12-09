// Bundle the browser's own modules. Dependency install scripts are not needed.
import { createHash } from "node:crypto";
import { mkdir, mkdtemp, readFile, rename, rm, writeFile } from "node:fs/promises";
import { basename, dirname, join, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { parse } from "acorn";
import { build } from "esbuild";

const ROOT = fileURLToPath(new URL("../", import.meta.url));
const STATIC = "src/dotagent/server/static";
const ENTRY = `${STATIC}/js/main.js`;
const OUT = `${STATIC}/bundle`;
const CLASSIC = '<script src="js/appearance/rules.js"></script>\n  <script src="js/boot.js"></script>';
const MODULE = '<script type="module" src="js/main.js"></script>';
const OPTIONS = {
  absWorkingDir: ROOT, bundle: true, minify: true, target: "es2022", write: false,
  legalComments: "inline", logLevel: "warning",
};
const SPLIT = {
  ...OPTIONS, format: "esm", splitting: true, metafile: true, outdir: OUT,
  entryNames: "[name]-[hash]", chunkNames: "part-[hash]",
  entryPoints: {
    app: ENTRY,
    character: `${STATIC}/js/character/character.js`,
    talk: `${STATIC}/js/talk.js`,
    charts: `${STATIC}/js/chatcardchart.js`,
    code: `${STATIC}/js/codeview.js`,
  },
};

function closure(outputs, entry, lazy) {
  const paths = new Set([entry]);
  for (const path of paths) {
    for (const edge of outputs[path].imports) {
      if (lazy || edge.kind !== "dynamic-import") paths.add(edge.path);
    }
  }
  return paths;
}

function sharedShell(main, inputs) {
  // Esbuild otherwise emits a chunk for each different set of pages using a module (dozens on the home).
  // Give lazy pages the same already-loaded shell, so its shared modules travel together and keep one state.
  // Never do this to the two catalogues: the shell awaits one and must not become its dependency.
  const lazy = new Set(Object.values(inputs).flatMap(({ imports }) => imports
    .filter(({ kind, path }) => kind === "dynamic-import" && !path.includes("/lang/"))
    .map(({ path }) => path)));
  const imports = parse(main, { ecmaVersion: "latest", sourceType: "module" }).body
    .filter(({ type }) => type === "ImportDeclaration")
    .map(({ source }) => `import ${JSON.stringify(source.value)};`)
    .join("\n");
  return {
    name: "shared-shell",
    setup(builder) {
      builder.onResolve({ filter: /^dot:shell$/ }, () => ({ path: "shell", namespace: "dot" }));
      builder.onLoad({ filter: /^shell$/, namespace: "dot" }, () => ({
        contents: imports, resolveDir: dirname(resolve(ROOT, ENTRY)),
      }));
      builder.onLoad({ filter: /\.js$/ }, async ({ path }) => {
        if (lazy.has(relative(ROOT, path).replaceAll("\\", "/"))) {
          return { contents: `import "dot:shell";\n${await readFile(path, "utf8")}`, resolveDir: dirname(path) };
        }
      });
    },
  };
}

/** Build only; do not write into the source tree. Return the HTML and JS buffers as one complete snapshot. */
export async function buildWeb() {
  const [main, html, graph, boot] = await Promise.all([
    readFile(resolve(ROOT, ENTRY), "utf8"),
    readFile(resolve(ROOT, STATIC, "index.html"), "utf8"),
    build(SPLIT),
    build({
      ...OPTIONS, format: "iife", stdin: {
        contents: 'import "./appearance/rules.js"; import "./boot.js";',
        resolveDir: resolve(ROOT, STATIC, "js"),
      },
    }),
  ]);
  if (!html.includes(CLASSIC) || !html.includes(MODULE)) throw new Error("Missing browser entries in index.html");
  const runtime = await build({ ...SPLIT, plugins: [sharedShell(main, graph.metafile.inputs)] });
  const { outputs } = runtime.metafile;
  const entry = Object.keys(outputs).find((path) => outputs[path].entryPoint === ENTRY);
  const initial = closure(outputs, entry, false);
  const all = closure(outputs, entry, true);
  const files = new Map(runtime.outputFiles
    .filter(({ path }) => all.has(relative(ROOT, path).replaceAll("\\", "/")))
    .map(({ path, contents }) => [basename(path), contents]));
  const bootFile = boot.outputFiles[0].contents;
  const bootName = `boot-${createHash("sha256").update(bootFile).digest("hex").slice(0, 16)}.js`;
  files.set(bootName, bootFile);
  const preloads = [...initial].filter((path) => path !== entry)
    .map((path) => `<link rel="modulepreload" href="/bundle/${basename(path)}">`).join("\n  ");
  const index = html.replace(CLASSIC, `<script src="/bundle/${bootName}"></script>`)
    .replace(MODULE, `${preloads}\n  <script type="module" src="/bundle/${basename(entry)}"></script>`);
  return { index, files, initial, entry, outputs };
}

async function writeWeb(out) {
  const { index, files, initial } = await buildWeb();
  await mkdir(dirname(out), { recursive: true });
  const staging = await mkdtemp(join(dirname(out), ".dot-web-"));
  try {
    const assets = [...files, ["index.html", index]];
    const manifest = Object.fromEntries(assets.map(([name, body]) => [name, createHash("sha256").update(body).digest("hex")]));
    await Promise.all(assets.map(([name, body]) => writeFile(join(staging, name), body)));
    await writeFile(join(staging, "assets.json"), `${JSON.stringify(manifest)}\n`);
    await rm(out, { recursive: true, force: true });
    await rename(staging, out);
  } finally {
    await rm(staging, { recursive: true, force: true });
  }
  console.log(`Web bundle: ${initial.size + 1} startup scripts before the selected language; ${files.size} scripts overall.`);
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  await writeWeb(process.argv[2] ? resolve(process.argv[2], "bundle") : resolve(ROOT, OUT));
}
