import { snapshot, localResults, localClaims, collectionQuery } from "./search";
export const origin =
  document.querySelector('meta[name="campus-api"]')?.content || "";
export const connected = ["https:", "http:"].includes(location.protocol);
export { snapshot };
export function eligible(d, filters) {
  return Object.entries(filters).every(
    ([k, v]) =>
      !v || (k === "semester" ? d.semesters?.includes(+v) : d[k] === v),
  );
}
export async function loadCatalog() {
  if (!connected) return snapshot;
  const list = [];
  for (let offset = 0; ; offset += 500) {
    const res = await fetch(origin + "/v1/notices?limit=500&offset=" + offset, {
      signal: AbortSignal.timeout(origin ? 90000 : 20000),
    });
    if (!res.ok) throw Error();
    const part = await res.json();
    list.push(...part);
    if (part.length < 500) return list;
  }
}
export async function requestAnswer(
  { question, category, previous_id, history, filters },
  signal,
  progress,
) {
  if (!connected) {
    const sources = localResults(
      question,
      category,
      INDEX,
      snapshot.filter((d) => eligible(d, filters)),
    );
    return {
      sources,
      claims: localClaims(question, sources),
      mode:
        collectionQuery(question) === "datesheets" ? "datesheets" : undefined,
    };
  }
  const r = await fetch(origin + "/v1/ask/stream", {
    method: "POST",
    signal,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      question,
      category,
      previous_id,
      history,
      ...filters,
      semester: Number(filters.semester) || null,
    }),
  });
  if (!r.ok)
    throw Error(
      r.status === 429
        ? "Too many questions. Please retry in a minute."
        : "The server cannot verify this collection right now.",
    );
  const reader = r.body.pipeThrough(new TextDecoderStream()).getReader();
  let pending = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    pending += value;
    const lines = pending.split("\n");
    pending = lines.pop();
    for (const line of lines) {
      if (!line) continue;
      const msg = JSON.parse(line);
      if (msg.event === "done") return msg.result;
      if (msg.event === "claim") progress(msg.claim);
    }
  }
  throw Error("The response was interrupted. Please try again.");
}
