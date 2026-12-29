import { build } from "esbuild";
import { readFileSync, writeFileSync } from "node:fs";
import { execFileSync } from "node:child_process";
const index = execFileSync(
  process.env.PYTHON || "python",
  ["../retrieval.py"],
  { encoding: "utf8" },
).trim();
const out = await build({
  entryPoints: ["src/app.jsx"],
  bundle: true,
  minify: true,
  write: false,
  define: { INDEX: index },
  legalComments: "inline",
});
const font = readFileSync(
  "node_modules/@fontsource-variable/dm-sans/files/dm-sans-latin-wght-normal.woff2",
).toString("base64");
const css = readFileSync("src/style.css", "utf8");
const license = readFileSync(
  "node_modules/@fontsource-variable/dm-sans/LICENSE",
  "utf8",
);
writeFileSync(
  "../UniQuery-RAG.html",
  `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="referrer" content="no-referrer"><title>UniQuery-RAG · GGSIPU notice assistant</title><style>/* ${license} */ @font-face{font-family:DM;src:url(data:font/woff2;base64,${font});font-weight:100 1000}${css}</style></head><body><div id="root"></div><script>${out.outputFiles[0].text.replaceAll("</script", "<\\/script")}</script></body></html>`,
);
