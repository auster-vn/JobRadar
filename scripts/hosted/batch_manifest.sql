CREATE SCHEMA IF NOT EXISTS jobradar_private;
CREATE TABLE IF NOT EXISTS jobradar_private.batch_manifests (
    batch_id uuid PRIMARY KEY, source text NOT NULL, normalizer text NOT NULL,
    payload_sha256 text NOT NULL, payload jsonb NOT NULL, recorded_at timestamptz NOT NULL DEFAULT now()
);
REVOKE ALL ON jobradar_private.batch_manifests FROM PUBLIC,anon,authenticated;

CREATE INDEX IF NOT EXISTS batch_manifests_scheduled_day
  ON jobradar_private.batch_manifests(source,(payload->>'scheduled_day'))
  WHERE normalizer='it-crawl-v2';

CREATE OR REPLACE FUNCTION jobradar_private.crawl_verified_cards(board text, scan_day text)
RETURNS SETOF text LANGUAGE sql STABLE AS $$
  SELECT latest.signature FROM (
    SELECT DISTINCT ON (item->>'platform_job_id') item->>'platform_job_id' AS source_id,
      item->>'listing_signature' AS signature,(item->>'expires_at')::timestamptz AS expires_at,
      (m.payload->>'started')::timestamptz AS started
    FROM jobradar_private.batch_manifests m
    CROSS JOIN LATERAL jsonb_array_elements(m.payload->'rows') item
    WHERE m.source=board AND m.normalizer='it-crawl-v2' AND m.payload->>'scheduled_day'=scan_day
    ORDER BY item->>'platform_job_id', (m.payload->>'started')::timestamptz DESC,m.batch_id DESC
  ) latest JOIN public.raw_jobs raw ON raw.platform=board AND raw.platform_job_id=latest.source_id
        AND raw.scraped_at=latest.started
    JOIN public.jobs j ON j.raw_job_id=raw.id AND j.is_active
  WHERE latest.signature IS NOT NULL AND latest.expires_at>now() AND j.expires_at>now()
$$;
REVOKE ALL ON FUNCTION jobradar_private.crawl_verified_cards(text,text) FROM PUBLIC,anon,authenticated;
