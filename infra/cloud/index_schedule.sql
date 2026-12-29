-- Only send requests while an approved passage needs an embedding.
select cron.schedule('campus-vector-refresh','* * * * *',$job$
 select net.http_post(
 url:='https://jdsjuzwhywgilauogmnw.supabase.co/functions/v1/campus-semantic',
 headers:=jsonb_build_object('Content-Type','application/json','x-campus-token',token),
 body:='{}'::jsonb,timeout_milliseconds:=45000)
 from campusrag.search_keys where purpose='refresh' and exists(select 1 from campusrag.to_embed);
$job$);
