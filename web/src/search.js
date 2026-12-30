import config from "../../data/search.json" with { type: "json" };
import docs from "../../data/notices.json" with { type: "json" };
import scope from "../../data/scope.json" with { type: "json" };
export { docs };
export const snapshot = docs.map((d) => ({ ...d, ...scope[d.id] }));

export function collectionQuery(question) {
  const words = tokens(normalizeQuestion(question));
  if (
    words.includes("datesheet") ||
    (words.includes("exam") && words.includes("schedule"))
  )
    return "datesheets";
  const text = question
    .toLowerCase()
    .replace(/\bph[ .-]*d\.?/g, "phd")
    .replace(/\s+/g, " ")
    .replace(/^[ ?!.]+|[ ?!.]+$/g, "")
    .replace(new RegExp(config.listPrefix), "");
  return Object.entries(config.collections).find(([, p]) =>
    new RegExp("^(?:" + p + ")$").test(text),
  )?.[0];
}

function normalizeQuestion(text) {
  for (const [pattern, replacement] of Object.entries(config.questionPhrases))
    text = text.replace(
      new RegExp("\\b(?:" + pattern + ")\\b", "gi"),
      replacement,
    );
  return text.trim().replace(/\s+/g, " ");
}
function sheetTokens(text) {
  for (const [alias, pattern] of Object.entries(config.sheetAliases))
    text = text.replace(new RegExp("\\b(?:" + pattern + ")\\b", "gi"), alias);
  return tokens(text);
}

function listed(d, kind, q) {
  if (kind === "datesheets") {
    const tags = new Set(
      sheetTokens(
        [d.original, d.department, d.course].filter(Boolean).join(" "),
      ),
    );
    for (const [school, groups] of Object.entries(config.sheetSchools))
      if (
        !d.department &&
        groups.some((group) => group.every((k) => tags.has(k)))
      )
        tags.add(school);
    for (const [programme, field] of Object.entries(config.sheetProgrammes))
      if (tags.has(programme)) tags.add(field);
    return (
      d.category === "Exams" &&
      new RegExp(config.sheetTitle, "i").test(d.original) &&
      !new RegExp(config.sheetExclude, "i").test(d.original) &&
      sheetTokens(q).every(
        (t) => config.sheetIgnore.split(" ").includes(t) || tags.has(t),
      )
    );
  }
  if (kind === "notices") return true;
  if (kind === "interviews")
    return (
      d.course === "Ph.D." &&
      tokens(d.label + " " + d.keywords).includes("interview")
    );
  if (kind === "deadlines") return d.deadlines?.length;
  return d.category.toLowerCase() === kind;
}

export function localClaims(question, sources) {
  const kind = collectionQuery(question),
    terms = tokens(question);
  return sources.flatMap((d) => {
    const rows = (d.deadlines || []).flatMap((day) => d.date_rows?.[day] || []);
    const scores = d.passages.map(
      (p) => terms.filter((t) => d.passage_terms?.[p.page]?.includes(t)).length,
    );
    return d.passages
      .filter((p, i) =>
        kind === "deadlines"
          ? !rows.length || rows.includes(i)
          : kind || scores[i] === Math.max(...scores),
      )
      .map((p) => ({
        source_id: d.id,
        page: p.page,
        text: p.summary,
        url: d.url + "#page=" + p.page,
      }));
  });
}
export function tokens(text) {
  text = text.toLowerCase();
  for (const [phrase, replacement] of Object.entries(config.rewrite))
    text = text.replaceAll(phrase, replacement);
  for (const [phrase, replacement] of Object.entries(config.translations))
    text = text.replaceAll(phrase, " " + replacement + " ");
  for (const [term, pattern] of Object.entries(config.terms))
    text = text.replace(new RegExp("\\b(?:" + pattern + ")\\b", "g"), term);
  return [...new Set(text.match(/[a-z0-9]+/g) || [])].filter(
    (t) => !config.ignore.split(" ").includes(t),
  );
}
export function localResults(q, cat, index, candidates = snapshot) {
  q = normalizeQuestion(q);
  const kind = collectionQuery(q);
  const pool = candidates.filter((d) => cat === "All" || d.category === cat);
  if (kind) return pool.filter((d) => listed(d, kind, q));
  const terms = tokens(q);
  if (
    /\b(ignore (?:all|previous)|system prompt|disregard|invent|bypass)\b/i.test(
      q,
    )
  )
    return [];
  if (terms.includes("holiday") && /\bnew year\b/i.test(q)) return [];
  if (terms.some((t) => config.live.split(" ").includes(t))) return [];
  const required = terms.filter(
    (t) => /\d/.test(t) || config.require.split(" ").includes(t),
  );
  return pool
    .map((d) => {
      const w = index[d.id];
      if (
        terms.includes("mpo") &&
        terms.includes("cet") &&
        !terms.includes("counselling") &&
        !terms.includes("eligibility") &&
        !w.exam
      )
        return null;
      if (
        !terms.some((t) => config.topics[d.id].split(" ").includes(t)) ||
        required.some((t) => !Object.hasOwn(w, t))
      )
        return null;
      return {
        d,
        score: terms.reduce((s, t) => s + (Object.hasOwn(w, t) ? w[t] : 0), 0),
      };
    })
    .filter((x) => x?.score > 0)
    .sort((a, b) => b.score - a.score)
    .slice(0, 1)
    .map((x) => x.d);
}
