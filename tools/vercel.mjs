// Only the public origin belongs in the client. Do not bundle the repository.
import { readFileSync, mkdirSync, writeFileSync } from "node:fs";
const origin = (process.env.CAMPUS_API_ORIGIN || "").trim().replace(/\/$/, "");
if (!/^https:\/\/[a-z0-9-]+\.onrender\.com$/.test(origin))
  throw Error("Set CAMPUS_API_ORIGIN to the HTTPS origin of your Render service");
const html = readFileSync("UniQuery-RAG.html", "utf8");
if (!html.includes("campus-api")) throw Error("Rebuild the React client first");
mkdirSync("public", {recursive:true});
writeFileSync("public/index.html", html.replace("<head>",
  `<head><meta name="campus-api" content="${origin}">`));
