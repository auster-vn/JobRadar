-- Apply as the hosted owner after collector_routes.sql and before pilot_reports.sql.
-- Keep private operational data and candidate labels outside the public API.
CREATE TABLE IF NOT EXISTS jobradar_private.scan_events (
  event_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  day date NOT NULL, source text NOT NULL, happened_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  status text NOT NULL, reason text, examined int NOT NULL, observations int NOT NULL
);
CREATE INDEX IF NOT EXISTS scan_events_lookup ON jobradar_private.scan_events(day,source,happened_at);
ALTER TABLE jobradar_private.crawl_scans
  ADD COLUMN IF NOT EXISTS first_claimed_at timestamptz,
  ADD COLUMN IF NOT EXISTS last_progress_at timestamptz;

CREATE OR REPLACE FUNCTION jobradar_private.record_scan_event() RETURNS trigger
LANGUAGE plpgsql SET search_path=pg_catalog AS $$
BEGIN
  IF NEW.status='running' AND NEW.attempt IS NOT NULL THEN
    NEW.first_claimed_at := coalesce(NEW.first_claimed_at,NEW.updated_at);
  END IF;
  IF TG_OP='UPDATE' AND (NEW.examined,NEW.observations,NEW.pages_read)
     IS DISTINCT FROM (OLD.examined,OLD.observations,OLD.pages_read) THEN
    NEW.last_progress_at := clock_timestamp();
  END IF;
  IF TG_OP='INSERT' OR NEW.status IN ('partial','failed','blocked','retry','completed')
     OR NEW.first_claimed_at IS DISTINCT FROM OLD.first_claimed_at THEN
    INSERT INTO jobradar_private.scan_events(day,source,status,reason,examined,observations)
    VALUES (NEW.day,NEW.source,NEW.status,NEW.last_error,NEW.examined,NEW.observations);
  END IF;
  RETURN NEW;
END $$;
CREATE OR REPLACE TRIGGER capture_scan_event BEFORE INSERT OR UPDATE ON jobradar_private.crawl_scans
  FOR EACH ROW EXECUTE FUNCTION jobradar_private.record_scan_event();

CREATE TABLE IF NOT EXISTS jobradar_private.job_versions (
  revision bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, job_id uuid NOT NULL,
  observed_at timestamptz NOT NULL DEFAULT clock_timestamp(), valid_to timestamptz,
  content_hash bytea NOT NULL, features jsonb NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS one_current_job_version
  ON jobradar_private.job_versions(job_id) WHERE valid_to IS NULL;
CREATE INDEX IF NOT EXISTS history_by_job
  ON jobradar_private.job_versions(job_id,observed_at);
CREATE OR REPLACE FUNCTION jobradar_private.snapshot_features(j public.jobs)
RETURNS jsonb LANGUAGE sql STABLE SET search_path=pg_catalog SET timezone='UTC' AS $$
 SELECT jsonb_build_object(
   'platform',j.platform,'source_id',j.platform_job_id,'company_id',j.company_id,
   'title',j.title,'role',regexp_replace(j.title_normalized,'^(Junior|Senior) ',''),
   'level',j.job_level,'city',j.location,'skills',j.skills_required,'optional',j.skills_nice_to_have,
   'min',j.salary_min,'max',j.salary_max,'currency',j.salary_currency,'negotiable',j.salary_negotiable,
   'experience',jsonb_build_array(j.experience_years_min,j.experience_years_max),
   'posted',j.posted_at,'expires',j.expires_at,'active',j.is_active,
   'evidence',(SELECT jsonb_strip_nulls(jsonb_build_object(
      'version',raw_json->>'feature_version','level_source',raw_json->>'level_source',
      'description_hash',raw_json->>'description_hash','pay_kind',raw_json->>'pay_kind',
      'source_currency',raw_json->>'source_currency','source_period',raw_json->>'source_period',
      'fx_policy',raw_json->>'fx_policy')) FROM public.raw_jobs WHERE id=j.raw_job_id))
$$;
CREATE OR REPLACE FUNCTION jobradar_private.capture_job_version() RETURNS trigger
LANGUAGE plpgsql SET search_path=pg_catalog AS $$
DECLARE doc jsonb; fingerprint bytea; t timestamptz := clock_timestamp();
BEGIN
  IF TG_OP='DELETE' THEN
    UPDATE jobradar_private.job_versions SET valid_to=t WHERE job_id=OLD.id AND valid_to IS NULL;
    RETURN OLD;
  END IF;
  IF NEW.platform NOT IN ('itviec','topcv','vietnamworks') THEN RETURN NEW; END IF;
  doc := jobradar_private.snapshot_features(NEW);
  fingerprint := sha256(convert_to(doc::text,'UTF8'));
  IF EXISTS (SELECT FROM jobradar_private.job_versions
      WHERE job_id=NEW.id AND valid_to IS NULL AND content_hash=fingerprint) THEN RETURN NEW; END IF;
  UPDATE jobradar_private.job_versions SET valid_to=t WHERE job_id=NEW.id AND valid_to IS NULL;
  INSERT INTO jobradar_private.job_versions(job_id,observed_at,content_hash,features)
    VALUES(NEW.id,t,fingerprint,doc);
  RETURN NEW;
END $$;
CREATE OR REPLACE TRIGGER capture_job_version AFTER INSERT OR UPDATE OR DELETE ON public.jobs
  FOR EACH ROW EXECUTE FUNCTION jobradar_private.capture_job_version();

-- Bootstrap only the current state. No retrospective first-seen timestamp is fabricated.
WITH seed AS MATERIALIZED (
  SELECT j.id,jobradar_private.snapshot_features(j) doc FROM public.jobs j
  WHERE j.platform IN ('itviec','topcv','vietnamworks') AND NOT EXISTS
    (SELECT FROM jobradar_private.job_versions v WHERE v.job_id=j.id AND v.valid_to IS NULL)
)
INSERT INTO jobradar_private.job_versions(job_id,content_hash,features)
 SELECT id,sha256(convert_to(doc::text,'UTF8')),doc FROM seed ON CONFLICT DO NOTHING;

CREATE OR REPLACE VIEW jobradar_private.source_progress AS
 SELECT s.*,
   CASE WHEN status IN ('queued','retry','running')
      AND now()>greatest(next_try,lease_until,updated_at,(day+time '07:05') AT TIME ZONE 'Asia/Ho_Chi_Minh')
        + interval '30 minutes' THEN true ELSE false END AS stalled
 FROM jobradar_private.crawl_scans s;

CREATE OR REPLACE VIEW jobradar_private.feature_store AS
 SELECT j.id, j.platform, j.created_at AS first_recorded_at, j.company_id,
   j.title, regexp_replace(j.title_normalized,'^(Junior|Senior) ','') AS role, j.job_level,
   j.location[1] AS primary_city, j.skills_required, j.experience_years_min, j.experience_years_max,
   j.salary_min,j.salary_max,j.posted_at,j.expires_at,j.is_active,
   v.revision, v.features->'evidence' AS evidence,
   encode(sha256(convert_to(concat_ws('|', j.company_id,
      lower(regexp_replace(j.title,'[[:space:]]+',' ','g')),j.location[1]),'UTF8')),'hex') AS duplicate_group
 FROM public.jobs j JOIN jobradar_private.job_versions v ON v.job_id=j.id AND v.valid_to IS NULL
 WHERE j.platform IN ('itviec','topcv','vietnamworks');

CREATE OR REPLACE VIEW jobradar_private.level_review AS
 SELECT id,platform,role,title,primary_city,experience_years_min,experience_years_max,revision,
   role IN ('Backend Developer','Business Analyst','QA Engineer')
     AND primary_city IN ('Ha Noi','Ho Chi Minh') AS pilot
 FROM jobradar_private.feature_store
 WHERE is_active AND expires_at>now() AND posted_at<=now() AND job_level IS NULL
   AND salary_min IS NOT NULL AND salary_max IS NOT NULL;

CREATE OR REPLACE VIEW jobradar_private.pay_quarantine AS
 SELECT r.platform,r.platform_job_id,r.scraped_at,r.raw_json->>'pay_kind' AS reason
 FROM public.raw_jobs r WHERE r.raw_json->>'pay_kind' IN ('invalid','unparsed');

-- Only complete source-days can contribute training labels for demand forecasting.
CREATE TABLE IF NOT EXISTS jobradar_private.daily_skill_counts (
  day date NOT NULL, source text NOT NULL, skill text NOT NULL, opened integer NOT NULL,
  PRIMARY KEY(day,source,skill)
);
CREATE OR REPLACE FUNCTION jobradar_private.refresh_skill_history() RETURNS void
LANGUAGE sql SET search_path=pg_catalog AS $$
 INSERT INTO jobradar_private.daily_skill_counts(day,source,skill,opened)
 SELECT s.day,s.source,skill,count(distinct j.id)
 FROM jobradar_private.crawl_scans s
 JOIN public.jobs j ON j.platform=s.source AND (j.created_at AT TIME ZONE 'Asia/Ho_Chi_Minh')::date=s.day
 CROSS JOIN LATERAL unnest(j.skills_required) skill
 WHERE s.status='completed' AND s.day<(now() AT TIME ZONE 'Asia/Ho_Chi_Minh')::date
   AND s.day>=(now() AT TIME ZONE 'Asia/Ho_Chi_Minh')::date-3
 GROUP BY s.day,s.source,skill ON CONFLICT(day,source,skill) DO NOTHING
$$;
REVOKE ALL ON jobradar_private.scan_events,jobradar_private.job_versions,
 jobradar_private.source_progress,jobradar_private.feature_store,jobradar_private.level_review,
 jobradar_private.pay_quarantine,jobradar_private.daily_skill_counts FROM PUBLIC,anon,authenticated;
REVOKE ALL ON FUNCTION jobradar_private.record_scan_event(),jobradar_private.snapshot_features(public.jobs),
 jobradar_private.capture_job_version(),jobradar_private.refresh_skill_history() FROM PUBLIC,anon,authenticated;

-- One row per source record and market. A fixed price has two identical bounds.
CREATE OR REPLACE VIEW jobradar_private.salary_facts AS
 SELECT m.record_id,m.source,m.is_live,
   CASE WHEN m.is_live THEN (j.posted_at AT TIME ZONE 'Asia/Ho_Chi_Minh')::date
        ELSE m.source_snapshot_date END AS source_snapshot_date,
   regexp_replace(m.title_normalized,'^(Junior|Senior) ','') AS title_normalized,
   m.job_level,m.location,m.salary_min,m.salary_max,(m.salary_min+m.salary_max)/2 AS midpoint,
   j.company_id
 FROM public.salary_market_data m LEFT JOIN public.jobs j ON j.id::text=m.record_id
 WHERE m.source IN ('itviec','topcv','vietnamworks','vietjobs_vinuniversity','topcv_archive')
   AND m.job_level IS NOT NULL AND m.salary_min BETWEEN 1000000 AND 200000000
   AND m.salary_max BETWEEN m.salary_min AND 200000000
   AND (j.id IS NULL OR (j.salary_currency='VND' AND NOT j.salary_negotiable));
REVOKE ALL ON jobradar_private.salary_facts FROM PUBLIC,anon,authenticated;
