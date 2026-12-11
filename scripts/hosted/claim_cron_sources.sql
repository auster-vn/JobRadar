-- The existing Python worker finishes missing sources and can run without the external cron.
INSERT INTO jobradar_private.daily_scrapes AS r (day,source,status,lease_until)
SELECT (now() AT TIME ZONE 'Asia/Ho_Chi_Minh')::date, source, 'running', now()+interval '25 minutes'
FROM unnest(ARRAY['itviec','topcv','vietnamworks']) AS source ORDER BY source
ON CONFLICT(day,source) DO UPDATE SET
  attempt=gen_random_uuid(), started_at=now(), lease_until=excluded.lease_until,
  status='running', last_error=NULL
WHERE r.status IN ('failed','partial') OR (r.status='running' AND r.lease_until <= now())
RETURNING source,attempt;
