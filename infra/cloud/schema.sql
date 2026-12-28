create schema if not exists campusrag;
revoke all on schema campusrag from public, anon, authenticated;
create table if not exists campusrag.records (key varchar primary key, value json not null);
create table if not exists campusrag.revisions (id serial primary key, key varchar, at varchar, value json);
create table if not exists campusrag.runs (id serial primary key, at varchar, value json);
create or replace function public.campus_catalog()
returns json language sql stable security definer set search_path = '' as $$
with dates as (select (now() at time zone 'Asia/Kolkata')::date as today),
active as (
 select key,value->'doc' d,value->>'status' status
 from campusrag.records, dates
 where value->>'status' in ('approved','listed','pending')
 and (value->'doc'->>'uploaded')::date <= today
 and (value->'doc'->>'uploaded')::date + interval '2 months' > today
)
select json_build_object(
 'documents',coalesce((select json_agg(
 case when status='approved' then d else json_build_object(
 'id',key,'label',d->>'original','original',d->>'original','url',d->>'url',
 'category',d->>'category','uploaded',d->>'uploaded','listings',d->'listings',
 'sha256',coalesce(d->>'sha256','link') || '-listing','keywords','','passages','[]'::json,'link_only',true
 ) end order by d->>'uploaded' desc,key) from active),'[]'::json),
 'last',(select row_to_json(r) from campusrag.runs r order by id desc limit 1)
);
$$;
revoke all on function public.campus_catalog() from public;
grant execute on function public.campus_catalog() to anon, authenticated;
insert into storage.buckets(id,name,public,allowed_mime_types)
values ('campus-notices','campus-notices',false,array['application/pdf'])
on conflict (id) do nothing;
