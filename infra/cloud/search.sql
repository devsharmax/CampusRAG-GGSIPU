create extension if not exists vector with schema extensions;
create extension if not exists pg_net with schema extensions;
create extension if not exists pg_cron;
create table if not exists campusrag.search_keys (
 purpose text primary key, token text not null default gen_random_uuid()::text
);
insert into campusrag.search_keys(purpose) values ('lookup'), ('refresh') on conflict do nothing;
create table if not exists campusrag.embeddings (
 notice text references campusrag.records(key) on delete cascade,
 pos int, fingerprint text not null, embedding extensions.vector(384) not null,
 primary key(notice,pos)
);
create or replace view campusrag.searchable as
select r.key notice,(p.ord-1)::int pos,
 md5((r.value->'doc'->>'sha256') || p.item::text) fingerprint,
 left(r.value->'doc'->>'label',200) || ' ' || left(p.item->>'summary',1000) content
from campusrag.records r
cross join lateral json_array_elements(r.value->'doc'->'passages') with ordinality as p(item,ord)
where r.value->>'status'='approved'
 and (r.value->'doc'->>'uploaded')::date <= (now() at time zone 'Asia/Kolkata')::date
 and (r.value->'doc'->>'uploaded')::date + interval '2 months' > (now() at time zone 'Asia/Kolkata')::date;
create or replace view campusrag.to_embed as
select s.* from campusrag.searchable s left join campusrag.embeddings e using(notice,pos)
where s.fingerprint is distinct from e.fingerprint;
create or replace function campusrag.invalidate_vectors() returns trigger language plpgsql set search_path='' as $$
begin
 if (old.value->'doc')::jsonb is distinct from (new.value->'doc')::jsonb or old.value->>'status' is distinct from new.value->>'status' then
  delete from campusrag.embeddings where notice=old.key;
 end if;
 return new;
end $$;
create or replace trigger invalidate_vectors after update on campusrag.records for each row execute function campusrag.invalidate_vectors();
