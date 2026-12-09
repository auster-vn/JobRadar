-- Install after deploying the worker to this project-owned HTTPS origin.
CREATE EXTENSION IF NOT EXISTS pg_net WITH SCHEMA extensions;
SELECT cron.schedule('jobradar-resume-crawl','*/2 * * * *',$task$
  SELECT jobradar_private.close_due_crawls();
  SELECT net.http_post(
    url:='https://jobradar-api-free.onrender.com/api/crawl/continue',
    headers:=jsonb_build_object('Content-Type','application/json','X-JobRadar-Worker-Key',
      (SELECT decrypted_secret FROM vault.decrypted_secrets WHERE name='jobradar_crawl_worker_key')),
    body:='{}'::jsonb,timeout_milliseconds:=90000)
  WHERE EXISTS (SELECT FROM jobradar_private.crawl_work_state('vietnamworks','render')
                WHERE ready_at<=now());
$task$);
