insert into campusrag.search_keys(purpose) values ('expire') on conflict do nothing;
-- Run at midnight IST and retry hourly while expired rows remain.
select cron.schedule('campus-expire','30 * * * *',$job$
 select net.http_post(
 url:='https://jdsjuzwhywgilauogmnw.supabase.co/functions/v1/campus-sync?op=expire',
 headers:=jsonb_build_object('Content-Type','application/json','x-campus-token',token),
 body:='{}'::jsonb,timeout_milliseconds:=45000)
 from campusrag.search_keys where purpose='expire' and exists (
 select 1 from (select value from campusrag.records union all select value from campusrag.revisions) r
 where (value->'doc'->>'uploaded')::date + interval '2 months' <= (now() at time zone 'Asia/Kolkata')::date
 );
$job$);
