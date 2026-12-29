import postgres from "npm:postgres@3.4.7";
const db = postgres(Deno.env.get("SUPABASE_DB_URL")!, {
  max: 1,
  prepare: false,
});
const model = new Supabase.ai.Session("gte-small");
async function vector(text: string) {
  const result = await model.run(text, { mean_pool: true, normalize: true });
  if (result.length !== 384) throw Error("embedding size");
  return JSON.stringify(Array.from(result));
}
Deno.serve(async (req) => {
  if (req.method !== "POST") return new Response(null, { status: 405 });
  try {
    const auth = req.headers.get("x-campus-token");
    if (!auth || auth.length !== 36) return new Response(null, { status: 401 });
    const [key] =
      await db`select purpose from campusrag.search_keys where token=${auth}`;
    if (!key) return new Response(null, { status: 403 });
    if (key.purpose === "refresh") {
      const rows =
        await db`select * from campusrag.to_embed order by notice,pos limit 12`;
      for (const r of rows) {
        const v = await vector(r.content);
        await db`insert into campusrag.embeddings(notice,pos,fingerprint,embedding)
     select notice,pos,fingerprint,${v}::extensions.vector from campusrag.searchable
     where notice=${r.notice} and pos=${r.pos} and fingerprint=${r.fingerprint}
     on conflict(notice,pos) do update set fingerprint=excluded.fingerprint,embedding=excluded.embedding`;
      }
      return Response.json({ processed: rows.length });
    }
    const { question } = await req.json();
    if (
      typeof question !== "string" ||
      !question.trim() ||
      question.length > 600
    )
      return new Response(null, { status: 400 });
    const v = await vector(question);
    const rows =
      await db`select e.notice,e.pos,1-(e.embedding operator(extensions.<=>) ${v}::extensions.vector) as score
  from campusrag.embeddings e join campusrag.searchable s using(notice,pos,fingerprint)
  order by score desc limit 40`;
    return Response.json({ hits: rows });
  } catch (err) {
    console.error(err.name, err.code);
    return new Response(null, { status: 503 });
  }
});
