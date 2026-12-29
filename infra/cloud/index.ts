// GitHub Actions is the only writer. Verify the workflow before touching any data.
import { createRemoteJWKSet, jwtVerify } from "npm:jose@6";
import postgres from "npm:postgres@3.4.7";

const issuer = "https://token.actions.githubusercontent.com";
const jwks = createRemoteJWKSet(new URL(issuer + "/.well-known/jwks"));
const repo = "devsharmax/CampusRAG-GGSIPU";
const db = postgres(Deno.env.get("SUPABASE_DB_URL")!, {
  prepare: false,
  max: 1,
});
const response = (data: unknown, status = 200) =>
  Response.json(data, { status });
Deno.serve(async (req) => {
  if (req.method !== "POST") return response({}, 405);
  const op = new URL(req.url).searchParams.get("op");
  try {
    if (op === "expire") {
      const key = req.headers.get("x-campus-token");
      if (!key || key.length !== 36) return response({}, 401);
      const [allowed] =
        await db`select 1 from campusrag.search_keys where purpose='expire' and token=${key}`;
      if (!allowed) return response({}, 403);
    } else {
      const token =
        req.headers.get("Authorization")?.match(/^Bearer (.+)$/)?.[1] ?? "";
      const { payload: p } = await jwtVerify(token, jwks, {
        algorithms: ["RS256"],
        issuer,
        audience: "campusrag-notices-jdsjuzwhywgilauogmnw",
        requiredClaims: ["exp", "iat"],
        maxTokenAge: "6m",
      });
      if (
        p.repository_id !== "1514085968" ||
        p.repository !== repo ||
        p.workflow_ref !==
          repo + "/.github/workflows/notices.yml@refs/heads/main" ||
        p.ref !== "refs/heads/main" ||
        !["workflow_dispatch", "schedule"].includes(String(p.event_name))
      )
        return response({}, 403);
    }
  } catch {
    return response({}, 401);
  }
  try {
    if (op === "pdf") {
      const bytes = new Uint8Array(await req.arrayBuffer());
      if (
        bytes.length > 12000000 ||
        new TextDecoder().decode(bytes.slice(0, 5)) !== "%PDF-"
      )
        return response({}, 400);
      const digest = Array.from(
        new Uint8Array(await crypto.subtle.digest("SHA-256", bytes)),
        (b) => b.toString(16).padStart(2, "0"),
      ).join("");
      const key = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!;
      const r = await fetch(
        Deno.env.get("SUPABASE_URL") +
          "/storage/v1/object/campus-notices/" +
          digest +
          ".pdf",
        {
          method: "POST",
          headers: {
            apikey: key,
            Authorization: "Bearer " + key,
            "Content-Type": "application/pdf",
            "x-upsert": "true",
          },
          body: bytes,
        },
      );
      return response({ digest }, r.ok ? 200 : 502);
    }
    return await db.begin(async (sql) => {
      await sql`select pg_advisory_xact_lock(78816355)`;
      const [version] =
        await sql`select coalesce(max(id),0) as id from campusrag.revisions`;
      if (op === "listings") {
        const docs = await req.json();
        if (
          !Array.isArray(docs) ||
          docs.length > 4000 ||
          docs.some(
            (m) =>
              !m.url?.startsWith("https://www.ipu.ac.in/") ||
              !m.id ||
              !m.original,
          )
        )
          return response({}, 400);
        const count = await sql`insert into campusrag.records(key,value)
          select d->>'id',json_build_object('doc',d,'status','listed','seen',null)
          from json_array_elements(${JSON.stringify(docs)}::text::json) d
          where (d->>'uploaded')::date + interval '2 months' > (now() at time zone 'Asia/Kolkata')::date
          on conflict(key) do nothing returning key`;
        return response({ listed: count.length });
      }
      if (op === "snapshot" || op === "expire") {
        // Delete expired versions, retaining blobs referenced by any unexpired version.
        const expired = await sql`with versions as (
          select value from campusrag.records union all select value from campusrag.revisions
        ), candidates as (
          select value->'doc'->>'sha256' digest,
            (value->'doc'->>'uploaded')::date + interval '2 months' <= (now() at time zone 'Asia/Kolkata')::date expired
          from versions
        ) select digest from candidates where digest ~ '^[0-9a-f]{64}$'
        group by digest having bool_and(coalesce(expired,false))`;
        const key = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!;
        for (let i = 0; i < expired.length; i += 100) {
          const prefixes = expired
            .slice(i, i + 100)
            .map((x) => x.digest + ".pdf");
          const removed = await fetch(
            Deno.env.get("SUPABASE_URL") + "/storage/v1/object/campus-notices",
            {
              method: "DELETE",
              headers: {
                apikey: key,
                Authorization: "Bearer " + key,
                "Content-Type": "application/json",
              },
              body: JSON.stringify({ prefixes }),
            },
          );
          if (!removed.ok) throw Error("Archive expiry failed");
        }
        await sql`delete from campusrag.revisions where (value->'doc'->>'uploaded')::date + interval '2 months' <= (now() at time zone 'Asia/Kolkata')::date`;
        await sql`delete from campusrag.records where (value->'doc'->>'uploaded')::date + interval '2 months' <= (now() at time zone 'Asia/Kolkata')::date`;
        if (op === "expire") return response({ expiredFiles: expired.length });
        const [current] =
          await sql`select coalesce(max(id),0) as id from campusrag.revisions`;
        const files =
          await sql`select name from storage.objects where bucket_id='campus-notices'`;
        const rows =
          await sql`select (value::jsonb - 'pages') as value from campusrag.records`;
        return response({
          version: current.id,
          archived: files.map((x) => x.name.slice(0, -4)),
          rows: rows.map((row) => row.value),
        });
      }
      if (op !== "commit") return response({}, 400);
      const { base, updates, report } = await req.json();
      if (base !== version.id) return response({}, 409);
      if (!Array.isArray(updates) || updates.length > 50)
        return response({}, 400);
      for (const row of updates) {
        if (!row.doc.url.startsWith("https://www.ipu.ac.in/") || !row.doc.id)
          throw Error("invalid notice");
        const data = JSON.stringify(row);
        await sql`insert into campusrag.records(key,value) values(${row.doc.id},${data}::text::json)
          on conflict(key) do update set value=case when excluded.value->'pages' is null
            and campusrag.records.value->'pages' is not null
            and campusrag.records.value->'doc'->>'sha256'=excluded.value->'doc'->>'sha256'
            then (excluded.value::jsonb || jsonb_build_object('pages',campusrag.records.value->'pages'))::json
            else excluded.value end`;
        const last =
          await sql`select value->>'status' as status,value->'doc' as doc from campusrag.revisions where key=${row.doc.id} order by id desc limit 1`;
        if (
          last[0]?.status !== row.status ||
          JSON.stringify(last[0]?.doc) !== JSON.stringify(row.doc)
        )
          await sql`insert into campusrag.revisions(key,at,value) values(${row.doc.id},now()::text,${data}::text::json)`;
      }
      await sql`insert into campusrag.runs(at,value) values(${new Date().toISOString()},${JSON.stringify(report)}::text::json)`;
      return response({ saved: updates.length });
    });
  } catch (e) {
    console.error("Sync failed", e.name, e.code);
    return response({}, 500);
  }
});
