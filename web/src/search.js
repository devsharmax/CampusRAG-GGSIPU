import config from "../../data/search.json" with { type: "json" };
import docs from "../../data/notices.json" with { type: "json" };
export { docs };
export function tokens(text) {
  text = text.toLowerCase();
  for (const [term, pattern] of Object.entries(config.terms))
    text = text.replace(new RegExp("\\b(?:" + pattern + ")\\b", "g"), term);
  return [...new Set(text.match(/[a-z0-9]+/g) || [])].filter(
    (t) => !config.ignore.split(" ").includes(t),
  );
}
export function localResults(q, cat, index) {
  const terms = tokens(q);
  if (terms.some((t) => config.live.split(" ").includes(t))) return [];
  const required = terms.filter(
    (t) => /\d/.test(t) || config.require.split(" ").includes(t),
  );
  return docs
    .filter((d) => cat === "All" || d.category === cat)
    .map((d) => {
      const w = index[d.id];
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
    .slice(0, 2)
    .map((x) => x.d);
}
