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

CREATE OR REPLACE FUNCTION jobradar_private.claim_routed_crawl(board text, collector text)
RETURNS TABLE(source text,attempt uuid,cursor_state jsonb,started_at timestamptz)
LANGUAGE sql AS $$
  UPDATE jobradar_private.crawl_scans AS r SET status='running',attempt=gen_random_uuid(),
    lease_until=now()+interval '4 minutes',updated_at=now()
  WHERE r.day=(now() AT TIME ZONE 'Asia/Ho_Chi_Minh')::date AND r.source=board AND r.runner=collector
    AND ((r.status IN ('queued','retry') AND r.next_try<=now())
      OR (r.status='running' AND r.lease_until<=now()))
  RETURNING r.source,r.attempt,r.cursor_state,now()
$$;
CREATE OR REPLACE FUNCTION jobradar_private.claim_crawl(board text)
RETURNS TABLE(source text,attempt uuid,cursor_state jsonb,started_at timestamptz)
LANGUAGE sql AS $$ SELECT * FROM jobradar_private.claim_routed_crawl(board,'render') $$;

CREATE OR REPLACE FUNCTION jobradar_private.collector_ticket() RETURNS text
LANGUAGE sql STABLE SET search_path = pg_catalog AS $$
  SELECT encode(extensions.hmac(
    'jobradar-python-collector-v1:'||(now() AT TIME ZONE 'Asia/Ho_Chi_Minh')::date::text,
    decrypted_secret,'sha256'),'hex')
  FROM vault.decrypted_secrets WHERE name='jobradar_crawl_worker_key'
$$;
REVOKE ALL ON FUNCTION jobradar_private.collector_ticket(),
  jobradar_private.claim_routed_crawl(text,text),jobradar_private.claim_crawl(text)
  FROM PUBLIC,anon,authenticated;
