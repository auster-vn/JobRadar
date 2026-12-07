-- Run on the JobRadar database. The dedicated trigger key stays in Supabase Vault.
CREATE SCHEMA IF NOT EXISTS jobradar_private;
REVOKE ALL ON SCHEMA jobradar_private FROM PUBLIC, anon, authenticated;
CREATE TABLE IF NOT EXISTS jobradar_private.daily_scrapes (
    day date NOT NULL,
    source text NOT NULL CHECK (source IN ('itviec', 'topcv', 'vietnamworks')),
    attempt uuid NOT NULL DEFAULT gen_random_uuid(),
    started_at timestamptz NOT NULL DEFAULT now(),
    status text NOT NULL CHECK (status IN ('running', 'completed', 'partial', 'failed')),
    last_error text,
    PRIMARY KEY (day, source)
);
REVOKE ALL ON jobradar_private.daily_scrapes FROM PUBLIC, anon, authenticated;
DO $$
BEGIN
  IF NOT EXISTS (SELECT FROM vault.secrets WHERE name = 'jobradar_daily_cron_key') THEN
    PERFORM vault.create_secret(encode(extensions.gen_random_bytes(32), 'hex'),
      'jobradar_daily_cron_key', 'JobRadar daily scrape trigger only');
  END IF;
END $$;
ALTER TABLE jobradar_private.daily_scrapes
  ADD COLUMN IF NOT EXISTS lease_until timestamptz NOT NULL DEFAULT (now() + interval '4 minutes');
