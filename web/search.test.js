import test from "node:test";
import assert from "node:assert/strict";
import cases from "../tests/cases.json" with { type: "json" };
import { execFileSync } from "node:child_process";
import { localResults } from "./src/search.js";
const index = JSON.parse(
  execFileSync(process.env.PYTHON || "python", ["../retrieval.py"], {
    encoding: "utf8",
  }),
);
for (const [q, want, cat = "All"] of cases)
  test(q, () => assert.equal(localResults(q, cat, index)[0]?.id ?? null, want));
