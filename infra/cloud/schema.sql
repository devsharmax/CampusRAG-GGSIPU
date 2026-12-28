create schema if not exists campusrag;
revoke all on schema campusrag from public, anon, authenticated;
create table if not exists campusrag.records (key varchar primary key, value json not null);
create table if not exists campusrag.revisions (id serial primary key, key varchar, at varchar, value json);
create table if not exists campusrag.runs (id serial primary key, at varchar, value json);
create or replace function public.campus_catalog()
returns json language sql stable security definer set search_path = '' as $$
select json_build_object(
  'documents', coalesce((select json_agg(t.doc order by t.uploaded desc,t.key)
     from (select key,value->'doc' doc,value->'doc'->>'uploaded' uploaded
           from campusrag.records where value->>'status'='approved'
           order by uploaded desc,key limit 30) t),'[]'::json),
  'last', (select row_to_json(r) from campusrag.runs r order by id desc limit 1)
);
$$;
revoke all on function public.campus_catalog() from public;
grant execute on function public.campus_catalog() to anon, authenticated;
insert into storage.buckets(id,name,public,allowed_mime_types)
values ('campus-notices','campus-notices',false,array['application/pdf'])
on conflict (id) do nothing;
