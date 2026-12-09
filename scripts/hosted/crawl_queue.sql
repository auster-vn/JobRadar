-- Private queue shared by the daily trigger and the Python collector.
CREATE SCHEMA IF NOT EXISTS jobradar_private;
CREATE TABLE IF NOT EXISTS jobradar_private.crawl_scans (
  day date NOT NULL,
  source text NOT NULL CHECK (source IN ('itviec','topcv','vietnamworks')),
  status text NOT NULL CHECK (status IN ('queued','running','retry','completed','partial','blocked','failed')),
  cursor_state jsonb NOT NULL DEFAULT '{"page":1}',
  attempt uuid,
  lease_until timestamptz,
  next_try timestamptz NOT NULL DEFAULT now(),
  failures integer NOT NULL DEFAULT 0,
  pages_read integer NOT NULL DEFAULT 0,
  examined integer NOT NULL DEFAULT 0,
  unverified integer NOT NULL DEFAULT 0,
  unavailable integer NOT NULL DEFAULT 0,
  ineligible integer NOT NULL DEFAULT 0,
  observations integer NOT NULL DEFAULT 0,
  jobs_new integer NOT NULL DEFAULT 0,
  jobs_updated integer NOT NULL DEFAULT 0,
  last_error text,
  updated_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY(day,source)
);
REVOKE ALL ON jobradar_private.crawl_scans FROM PUBLIC,anon,authenticated;

CREATE OR REPLACE FUNCTION jobradar_private.crawl_deadline(run_day date) RETURNS timestamptz
LANGUAGE sql STABLE AS $$
  SELECT ((run_day + time '07:05') AT TIME ZONE 'Asia/Ho_Chi_Minh') + interval '30 hours'
$$;

CREATE OR REPLACE FUNCTION jobradar_private.close_due_crawls() RETURNS void LANGUAGE sql AS $$
  UPDATE jobradar_private.crawl_scans SET status='partial',last_error='deadline_elapsed',
    attempt=NULL,lease_until=NULL,updated_at=now()
  WHERE status IN ('queued','retry','running') AND now()>=jobradar_private.crawl_deadline(day)
$$;

CREATE OR REPLACE FUNCTION jobradar_private.start_crawl() RETURNS integer LANGUAGE plpgsql AS $$
DECLARE vn_day date := (now() AT TIME ZONE 'Asia/Ho_Chi_Minh')::date;
  added integer;
BEGIN
  PERFORM jobradar_private.close_due_crawls();
  INSERT INTO jobradar_private.crawl_scans(day,source,status)
    SELECT vn_day,s,'queued'
    FROM unnest(ARRAY['itviec','topcv','vietnamworks']) AS s ORDER BY s
    ON CONFLICT(day,source) DO NOTHING;
  GET DIAGNOSTICS added=ROW_COUNT;
  RETURN added;
END $$;

CREATE OR REPLACE FUNCTION jobradar_private.claim_crawl(board text)
RETURNS TABLE(source text,attempt uuid,cursor_state jsonb,started_at timestamptz)
LANGUAGE sql AS $$
  UPDATE jobradar_private.crawl_scans AS r
  SET status='running', attempt=gen_random_uuid(),lease_until=now()+interval '4 minutes',updated_at=now()
  WHERE r.day=(now() AT TIME ZONE 'Asia/Ho_Chi_Minh')::date AND r.source=board
    AND ((r.status IN ('queued','retry') AND r.next_try<=now())
      OR (r.status='running' AND r.lease_until<=now()))
  RETURNING r.source,r.attempt,r.cursor_state,now()
$$;

DO $$
BEGIN
  IF NOT EXISTS (SELECT FROM vault.secrets WHERE name='jobradar_crawl_worker_key') THEN
    PERFORM vault.create_secret(encode(extensions.gen_random_bytes(32),'hex'),'jobradar_crawl_worker_key',
      'Private wake-up for the JobRadar Python worker');
  END IF;
END $$;
REVOKE ALL ON FUNCTION jobradar_private.crawl_deadline(date),jobradar_private.close_due_crawls(),
  jobradar_private.start_crawl(),jobradar_private.claim_crawl(text)
  FROM PUBLIC,anon,authenticated;
