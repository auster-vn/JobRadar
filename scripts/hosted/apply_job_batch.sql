BEGIN;
-- Serialize daily imports and manual replays. The same file has a stable batch ID.
SELECT pg_advisory_xact_lock(849413611);
CREATE TEMP TABLE jr_batch ON COMMIT DROP AS
SELECT (doc->>'id')::uuid AS id, doc->>'source' AS source,
       (doc->>'started')::timestamptz AS started, (doc->>'errors')::int AS errors, doc->'rows' AS rows, doc AS payload
FROM (SELECT convert_from(decode('ENCODED_JOB_BATCH','base64'),'UTF8')::jsonb AS doc) b;

-- Preserve exactly the normalized input used by the importer, including old-format files.
INSERT INTO jobradar_private.batch_manifests(batch_id,source,normalizer,payload_sha256,payload)
SELECT id,source,coalesce(payload->>'normalizer','legacy-v1'),
       encode(sha256(convert_to(payload::text,'UTF8')),'hex'),payload FROM jr_batch
ON CONFLICT(batch_id) DO NOTHING;
DO $manifest$
BEGIN
  IF EXISTS (SELECT FROM jr_batch b JOIN jobradar_private.batch_manifests m ON m.batch_id=b.id
             WHERE m.payload_sha256<>encode(sha256(convert_to(b.payload::text,'UTF8')),'hex')) THEN
    RAISE EXCEPTION 'Conflicting payload for existing JobRadar batch';
  END IF;
END $manifest$;

CREATE TEMP TABLE jr_input ON COMMIT DROP AS
SELECT b.source, b.started, r.*, j.id IS NULL AS is_new
FROM jr_batch b CROSS JOIN LATERAL jsonb_to_recordset(b.rows) AS r(
  platform_job_id text, source_url text, title text, title_normalized text, job_level text,
  company_name text, company_key text, location text[], skills text[], job_type text,
  posted_at timestamptz, expires_at timestamptz, salary_text text, salary_min numeric, salary_max numeric,
  salary_negotiable boolean, experience_years_min int, experience_years_max int,
  feature_version text, level_source text, optional_skills text[], description_hash text,
  pay_kind text, source_currency text, source_period text, fx_policy text)
LEFT JOIN public.jobs j ON (j.platform,j.platform_job_id)=(b.source,r.platform_job_id)
LEFT JOIN public.raw_jobs old ON (old.platform,old.platform_job_id)=(b.source,r.platform_job_id)
WHERE NOT EXISTS (SELECT FROM public.scrape_batches done WHERE done.id=b.id)
  AND (old.scraped_at IS NULL OR old.scraped_at <= b.started)
  AND b.source IN ('itviec','topcv','vietnamworks')
  AND coalesce(cardinality(r.location),0)>0 AND nullif(trim(r.title),'') IS NOT NULL
  AND r.expires_at > now() AND r.posted_at <= now();

-- Retain rejected compensation in the immutable input, but never publish a bad range.
UPDATE jr_input SET salary_min=NULL,salary_max=NULL,pay_kind='invalid'
WHERE salary_min NOT BETWEEN 1000000 AND 200000000 OR salary_max NOT BETWEEN 1000000 AND 200000000
   OR salary_min>salary_max OR (salary_negotiable AND coalesce(salary_min,salary_max) IS NOT NULL);

INSERT INTO public.companies(name,name_normalized)
SELECT DISTINCT ON (company_key) company_name,company_key FROM jr_input ORDER BY company_key,company_name
ON CONFLICT(name_normalized) DO NOTHING;

INSERT INTO public.raw_jobs(platform,platform_job_id,raw_json,scraped_at,processed)
SELECT source,platform_job_id,(to_jsonb(r) - 'is_new' - 'company_key') ||
       jsonb_build_object('platform',source,'scraped_at',started),started,true FROM jr_input r
ON CONFLICT(platform,platform_job_id) DO UPDATE
SET raw_json=excluded.raw_json, scraped_at=excluded.scraped_at, processed=true, error=NULL
WHERE public.raw_jobs.scraped_at <= excluded.scraped_at;

INSERT INTO public.jobs AS j(raw_job_id,platform,platform_job_id,source_url,company_id,title,
  title_normalized,job_level,job_type,location,skills_required,skills_nice_to_have,
  posted_at,expires_at,salary_min,salary_max,salary_currency,salary_negotiable,
  experience_years_min,experience_years_max,is_active,description_cleaned)
SELECT raw.id,r.source,r.platform_job_id,r.source_url,c.id,r.title,r.title_normalized,r.job_level,
  r.job_type,r.location,r.skills,coalesce(r.optional_skills,'{}'),r.posted_at,r.expires_at,r.salary_min,r.salary_max,'VND',
  r.salary_negotiable,r.experience_years_min,r.experience_years_max,true,
  concat_ws(' · ',r.company_name,r.title,array_to_string(r.skills,', '))
FROM jr_input r JOIN public.companies c ON c.name_normalized=r.company_key
JOIN public.raw_jobs raw ON (raw.platform,raw.platform_job_id)=(r.source,r.platform_job_id)
WHERE raw.scraped_at=r.started
ON CONFLICT(platform,platform_job_id) DO UPDATE SET
  raw_job_id=excluded.raw_job_id, source_url=excluded.source_url, company_id=excluded.company_id,
  title=excluded.title, title_normalized=excluded.title_normalized, job_level=coalesce(excluded.job_level,j.job_level),
  location=excluded.location, job_type=coalesce(excluded.job_type,j.job_type),
  skills_required=CASE WHEN cardinality(excluded.skills_required)>0 THEN excluded.skills_required ELSE j.skills_required END,
  skills_nice_to_have=CASE WHEN cardinality(excluded.skills_nice_to_have)>0
    THEN excluded.skills_nice_to_have ELSE j.skills_nice_to_have END,
  description_cleaned=coalesce(j.description_raw,excluded.description_cleaned),
  posted_at=least(j.posted_at,excluded.posted_at),expires_at=excluded.expires_at,
  salary_min=CASE WHEN excluded.salary_negotiable THEN NULL WHEN excluded.salary_max IS NULL AND excluded.salary_min IS NULL THEN j.salary_min ELSE excluded.salary_min END,
  salary_max=CASE WHEN excluded.salary_negotiable THEN NULL WHEN excluded.salary_max IS NULL AND excluded.salary_min IS NULL THEN j.salary_max ELSE excluded.salary_max END,
  salary_negotiable=CASE WHEN excluded.salary_negotiable THEN true WHEN excluded.salary_max IS NULL AND excluded.salary_min IS NULL
    AND (j.salary_min IS NOT NULL OR j.salary_max IS NOT NULL) THEN j.salary_negotiable ELSE excluded.salary_negotiable END,
  experience_years_min=coalesce(excluded.experience_years_min,j.experience_years_min),
  experience_years_max=coalesce(excluded.experience_years_max,j.experience_years_max),
  is_active=true,updated_at=now();

UPDATE public.jobs SET is_active=false,updated_at=now()
WHERE platform=(SELECT source FROM jr_batch) AND is_active AND expires_at <= now();

INSERT INTO public.scrape_batches(id,platform,started_at,completed_at,jobs_found,jobs_new,jobs_updated,errors,status)
SELECT id,source,started,now(),jsonb_array_length(rows),
       (SELECT count(*) FROM jr_input WHERE is_new),(SELECT count(*) FROM jr_input WHERE NOT is_new),
       errors,CASE WHEN errors=0 THEN 'completed' WHEN jsonb_array_length(rows)=0 THEN 'failed' ELSE 'partial' END
FROM jr_batch ON CONFLICT(id) DO NOTHING;
SELECT platform,jobs_found,jobs_new,jobs_updated,errors,status
FROM public.scrape_batches WHERE id=(SELECT id FROM jr_batch);
COMMIT;
