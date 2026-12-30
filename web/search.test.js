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

import benchmark from "../eval/cases.json" with { type: "json" };
import { localClaims, snapshot } from "./src/search.js";

for (const [question, target, page, fragment] of benchmark) {
  test("Offline evidence · " + question, () => {
    const sources = localResults(question, "All", index);
    const claims = localClaims(question, sources);
    if (!target) return assert.equal(sources.length, 0);
    assert.equal(sources[0]?.id, target);
    assert.ok(
      claims.some(
        (c) =>
          c.source_id === target &&
          c.page === page &&
          c.text.includes(fragment) &&
          c.url === sources[0].url + "#page=" + page,
      ),
    );
  });
}
test("List every reviewed notice and preserve topic filters", () => {
  assert.equal(snapshot.length, 30);
  const all = localResults("Show the past 30 notices", "All", index);
  assert.deepEqual(all, snapshot);
  assert.deepEqual(
    localResults("List all notices", "Exams", index),
    snapshot.filter((d) => d.category === "Exams"),
  );
  assert.equal(
    localResults("When are the Ph.D. interviews?", "All", index).length,
    6,
  );
  assert.deepEqual(
    localResults("List all deadlines", "All", index),
    snapshot.filter((d) => d.deadlines?.length),
  );
});
test("Date sheets exclude marks and admit card notices", () => {
  for (const prompt of [
    "datesheet",
    "exam timetable",
    "show all date sheets",
    "डेटशीट",
  ]) {
    const ids = localResults(prompt, "All", index).map((d) => d.id);
    assert.ok(ids.includes("bds"));
    assert.ok(!ids.includes("marks"));
    assert.ok(!ids.includes("entry"));
  }
  assert.deepEqual(
    localResults("B.Tech datesheet", "All", index).map((d) => d.id),
    ["usar"],
  );
});

test("School timetable queries include programme titles and ignore drafts", () => {
  const candidates = [
    { original: "Final date sheet of B.ARCH" },
    { original: "Proposed date sheet of B.ARCH" },
    { original: "Final datesheet for B.Tech (A&R, AI&DS, IIOT & AIML)" },
    {
      original: "Final date sheet for postgraduate students",
      department: "USAR",
    },
  ].map((d) => ({ ...d, category: "Exams" }));
  assert.deepEqual(localResults("USAP datesheet", "All", index, candidates), [
    candidates[0],
  ]);
  assert.deepEqual(
    localResults("USAR datesheet", "All", index, candidates),
    candidates.slice(2),
  );
  assert.deepEqual(
    localResults("USARD datesheet", "All", index, candidates),
    [],
  );
});

test("Natural requests preserve programme and exam type", () => {
  const docs = [
    { original: "Final Date Sheet B.Tech IIoT end term", category: "Exams" },
    { original: "Date Sheet B.Tech IIoT mid term", category: "Exams" },
  ];
  assert.deepEqual(localResults("IIoT end sem datesheet", "All", index, docs), [
    docs[0],
  ]);
});
