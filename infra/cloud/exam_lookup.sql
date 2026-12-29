-- Reuse approved JSON rows and their lifetime. No copy of the PDFs or passages.
create or replace function public.campus_exam_lookup(p_codes text[])
returns json language sql stable security definer set search_path = '' as $$
with active as (
 select key, value->'doc' d
 from campusrag.records
 where value->>'status'='approved'
 and (value->'doc'->>'uploaded')::date <= (now() at time zone 'Asia/Kolkata')::date
 and (value->'doc'->>'uploaded')::date + interval '2 months' > (now() at time zone 'Asia/Kolkata')::date
), papers as (
 select key as notice,d->>'sha256' as digest,p.ord-1 as pos,p.item->'exam' as exam
 from active cross join lateral json_array_elements(d->'passages') with ordinality p(item,ord)
 where p.item->'exam'->>'code'=any(p_codes)
 and cardinality(p_codes) between 1 and 128
)
select coalesce(json_agg(papers),'[]'::json) from papers;
$$;
revoke all on function public.campus_exam_lookup(text[]) from public;
grant execute on function public.campus_exam_lookup(text[]) to anon, authenticated;
