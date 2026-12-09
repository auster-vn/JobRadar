-- Fixed assignments for the three collectors. A refusal never changes runner.
ALTER TABLE jobradar_private.crawl_scans ADD COLUMN IF NOT EXISTS runner text
  GENERATED ALWAYS AS (CASE WHEN source='vietnamworks' THEN 'render' ELSE 'python' END) STORED;
DO $migration$
BEGIN
  IF NOT EXISTS (SELECT FROM information_schema.columns WHERE table_schema='jobradar_private'
      AND table_name='crawl_scans' AND column_name='last_render_error') THEN
    ALTER TABLE jobradar_private.crawl_scans ADD COLUMN last_render_error text;
    -- Preserve the retired Render attempt and hand the checkpoint back to its designated owner once.
    UPDATE jobradar_private.crawl_scans SET last_render_error=last_error,status='queued',
      next_try=now(),last_error=NULL,failures=0,attempt=NULL,lease_until=NULL,updated_at=now()
    WHERE runner='python' AND status IN ('running','retry','blocked')
      AND day=(now() AT TIME ZONE 'Asia/Ho_Chi_Minh')::date;
  END IF;
END $migration$;

ALTER TABLE jobradar_private.crawl_scans ADD COLUMN IF NOT EXISTS duplicates_skipped integer NOT NULL DEFAULT 0;

-- Store a source's learned pace with its run so recovery cannot reset it.
ALTER TABLE jobradar_private.crawl_scans ADD COLUMN IF NOT EXISTS request_interval_seconds
  integer NOT NULL DEFAULT 0 CHECK (request_interval_seconds BETWEEN 0 AND 30);
UPDATE jobradar_private.crawl_scans SET request_interval_seconds=CASE source WHEN 'topcv' THEN 20 ELSE 10 END
  WHERE runner='python' AND status IN ('queued','running','retry')
    AND last_error='http_429' AND request_interval_seconds=0;

-- A source stays on its oldest unfinished run, including while that run is waiting.
CREATE OR REPLACE FUNCTION jobradar_private.crawl_work_state(board text, collector text,
    as_of timestamptz DEFAULT now())
RETURNS TABLE(day date,status text,ready_at timestamptz) LANGUAGE sql STABLE AS $$
  SELECT r.day,r.status,greatest(r.next_try,r.lease_until,
    (SELECT max(old.next_try) FROM jobradar_private.crawl_scans old
     WHERE old.source=r.source AND old.day<r.day AND old.next_try>as_of))
  FROM jobradar_private.crawl_scans r
  WHERE r.source=board AND r.runner=collector AND r.status IN ('queued','retry','running')
    AND r.day BETWEEN (as_of AT TIME ZONE 'Asia/Ho_Chi_Minh')::date-1
                  AND (as_of AT TIME ZONE 'Asia/Ho_Chi_Minh')::date
    AND as_of<jobradar_private.crawl_deadline(r.day)
  ORDER BY r.day LIMIT 1
$$;

CREATE OR REPLACE FUNCTION jobradar_private.claim_routed_crawl(board text, collector text, through_day date)
RETURNS TABLE(source text,attempt uuid,cursor_state jsonb,started_at timestamptz)
LANGUAGE sql AS $$
  UPDATE jobradar_private.crawl_scans AS r SET status='running',attempt=gen_random_uuid(),
    lease_until=least(now()+interval '4 minutes',jobradar_private.crawl_deadline(r.day)),updated_at=now()
  FROM jobradar_private.crawl_work_state(board,collector) w
  WHERE r.day=w.day AND w.day<=through_day AND w.ready_at<=now() AND r.source=board AND r.runner=collector
    AND ((r.status IN ('queued','retry') AND r.next_try<=now())
      OR (r.status='running' AND r.lease_until<=now()))
  RETURNING r.source,r.attempt,r.cursor_state || jsonb_build_object('scheduled_day',r.day) ||
    CASE WHEN r.request_interval_seconds>0 THEN jsonb_build_object('min_interval',r.request_interval_seconds)
         ELSE '{}'::jsonb END,now()
$$;
CREATE OR REPLACE FUNCTION jobradar_private.claim_routed_crawl(board text, collector text)
RETURNS TABLE(source text,attempt uuid,cursor_state jsonb,started_at timestamptz)
LANGUAGE sql AS $$ SELECT * FROM jobradar_private.claim_routed_crawl(board,collector,
  (now() AT TIME ZONE 'Asia/Ho_Chi_Minh')::date) $$;
CREATE OR REPLACE FUNCTION jobradar_private.claim_crawl(board text)
RETURNS TABLE(source text,attempt uuid,cursor_state jsonb,started_at timestamptz)
LANGUAGE sql AS $$ SELECT * FROM jobradar_private.claim_routed_crawl(board,'render') $$;

CREATE OR REPLACE FUNCTION jobradar_private.collector_ticket(run_day date) RETURNS text
LANGUAGE sql STABLE SET search_path = pg_catalog AS $$
  SELECT encode(extensions.hmac(
    'jobradar-python-collector-v1:'||to_char(run_day,'YYYY-MM-DD'),
    decrypted_secret,'sha256'),'hex')
  FROM vault.decrypted_secrets WHERE name='jobradar_crawl_worker_key'
$$;
CREATE OR REPLACE FUNCTION jobradar_private.collector_ticket() RETURNS text
LANGUAGE sql STABLE AS $$ SELECT jobradar_private.collector_ticket(
  (now() AT TIME ZONE 'Asia/Ho_Chi_Minh')::date) $$;

CREATE OR REPLACE FUNCTION jobradar_private.collector_key_day(presented text) RETURNS date
LANGUAGE sql STABLE AS $$
  WITH dates AS (SELECT (now() AT TIME ZONE 'Asia/Ho_Chi_Minh')::date-i AS d
    FROM generate_series(0,1) i)
  SELECT d FROM dates WHERE now()<jobradar_private.crawl_deadline(d)
    AND extensions.digest(jobradar_private.collector_ticket(d),'sha256')
        =extensions.digest(presented,'sha256')
$$;

REVOKE ALL ON FUNCTION jobradar_private.collector_ticket(),jobradar_private.collector_ticket(date),
  jobradar_private.collector_key_day(text),jobradar_private.crawl_work_state(text,text,timestamptz),
  jobradar_private.claim_routed_crawl(text,text,date),jobradar_private.claim_routed_crawl(text,text),
  jobradar_private.claim_crawl(text) FROM PUBLIC,anon,authenticated;
