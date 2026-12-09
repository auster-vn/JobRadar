-- The archive and its inputs are private. Only the published aggregate is readable by the web.
CREATE SCHEMA IF NOT EXISTS jobradar_private;
CREATE TABLE IF NOT EXISTS jobradar_private.report_versions (
    version text PRIMARY KEY, published_at timestamptz NOT NULL DEFAULT now(),
    payload jsonb NOT NULL, inputs jsonb NOT NULL
);
CREATE TABLE IF NOT EXISTS jobradar_private.report_pointer (
    singleton boolean PRIMARY KEY CHECK (singleton),
    version text NOT NULL REFERENCES jobradar_private.report_versions(version)
);
REVOKE ALL ON SCHEMA jobradar_private FROM PUBLIC;
REVOKE ALL ON jobradar_private.report_versions, jobradar_private.report_pointer FROM PUBLIC;

CREATE OR REPLACE FUNCTION jobradar_private.publish_report() RETURNS text
LANGUAGE plpgsql SET search_path = pg_catalog AS $$
DECLARE
    report jsonb;
    lineage jsonb;
    fingerprint text;
    inserted integer;
    report_day date := (now() AT TIME ZONE 'Asia/Ho_Chi_Minh')::date;
BEGIN
    PERFORM pg_advisory_xact_lock(849413612);
    WITH open_jobs AS MATERIALIZED (
        SELECT j.* FROM public.jobs j WHERE j.platform <> 'demo' AND j.is_active
        AND (j.expires_at IS NULL OR j.expires_at > now())
        AND (j.posted_at IS NULL OR j.posted_at <= now())
    ), samples AS MATERIALIZED (
        SELECT DISTINCT m.record_id, m.source, m.source_snapshot_date, m.title_normalized AS title,
          m.job_level AS level, m.location, coalesce((m.salary_min+m.salary_max)/2,m.salary_min,m.salary_max) AS midpoint
        FROM public.salary_market_data m
        WHERE m.source <> 'demo' AND m.title_normalized IN ('Backend Developer','Business Analyst','QA Engineer')
          AND m.job_level = 'mid' AND m.location IN ('Ha Noi','Ho Chi Minh')
          AND m.source_snapshot_date BETWEEN
            (report_day - CASE WHEN m.is_live THEN interval '6 months' ELSE interval '24 months' END) AND report_day
          AND (m.salary_min IS NULL OR m.salary_max IS NULL OR m.salary_min<=m.salary_max)
          AND coalesce((m.salary_min+m.salary_max)/2,m.salary_min,m.salary_max) BETWEEN 1000000 AND 200000000
          AND NOT EXISTS (SELECT 1 FROM public.jobs j WHERE j.id::text=m.record_id
                          AND (j.salary_currency IS DISTINCT FROM 'VND' OR j.salary_negotiable))
    ), quantiles AS (
        SELECT title,level,location,count(*) AS sample_size, min(source_snapshot_date) period_start,
          max(source_snapshot_date) period_end, array_agg(DISTINCT source ORDER BY source) sources,
          percentile_cont(0.25) WITHIN GROUP (ORDER BY midpoint)::bigint p25,
          percentile_cont(0.5) WITHIN GROUP (ORDER BY midpoint)::bigint median,
          percentile_cont(0.75) WITHIN GROUP (ORDER BY midpoint)::bigint p75
        FROM samples GROUP BY title,level,location
    ), segments AS (
        SELECT role.title, 'mid'::text AS level, city.location, coalesce(q.sample_size,0) AS sample_size,
          q.period_start,q.period_end,coalesce(q.sources,'{}'::text[]) AS sources,
          CASE WHEN q.sample_size>=3 THEN q.p25 END AS p25,
          CASE WHEN q.sample_size>=3 THEN q.median END AS median,
          CASE WHEN q.sample_size>=3 THEN q.p75 END AS p75,
          (SELECT count(*) FROM open_jobs o WHERE o.title_normalized=role.title AND o.job_level='mid'
            AND city.location=ANY(o.location) AND o.posted_at>=now()-interval '90 days') AS open_jobs_90d,
          coalesce((SELECT jsonb_agg(to_jsonb(k) ORDER BY k.job_count DESC,k.skill) FROM (
            SELECT skill,count(DISTINCT o.id) job_count FROM open_jobs o CROSS JOIN LATERAL unnest(o.skills_required) skill
            WHERE o.title_normalized=role.title AND o.job_level='mid' AND city.location=ANY(o.location)
              AND o.posted_at>=now()-interval '90 days' GROUP BY skill ORDER BY job_count DESC,skill LIMIT 10
          ) k),'[]') AS skills
        FROM unnest(ARRAY['Backend Developer','Business Analyst','QA Engineer']) role(title)
        CROSS JOIN unnest(ARRAY['Ho Chi Minh','Ha Noi']) city(location)
        LEFT JOIN quantiles q ON q.title=role.title AND q.location=city.location AND q.level='mid'
    ), coverage AS (
        SELECT s.source, last_run.id AS batch_id,coalesce(scan.status,last_run.status) AS status,
          last_run.completed_at,success.completed_at AS last_success,scan.day AS scan_day,scan.pages_read,
          count(o.id) AS open_jobs, count(o.id) FILTER (WHERE o.salary_min IS NULL AND o.salary_max IS NULL) AS missing_salary,
          count(o.id) FILTER (WHERE coalesce(cardinality(o.location),0)=0) AS missing_location,
          count(o.id) FILTER (WHERE o.job_level IS NULL) AS missing_level
        FROM unnest(ARRAY['itviec','topcv','vietnamworks']) s(source)
        LEFT JOIN LATERAL (SELECT day,status,pages_read FROM jobradar_private.crawl_scans
          WHERE source=s.source ORDER BY day DESC LIMIT 1) scan ON true
        LEFT JOIN LATERAL (SELECT id,status,completed_at FROM public.scrape_batches
          WHERE platform=s.source ORDER BY started_at DESC,id DESC LIMIT 1) last_run ON true
        LEFT JOIN LATERAL (SELECT max(completed_at) AS completed_at FROM public.scrape_batches
          WHERE platform=s.source AND status='completed' AND jobs_found>0) success ON true
        LEFT JOIN open_jobs o ON o.platform=s.source
        GROUP BY s.source,last_run.id,last_run.status,last_run.completed_at,success.completed_at,
          scan.status,scan.day,scan.pages_read
    ), overview AS (
        SELECT count(*) active_jobs, count(DISTINCT company_id) companies,
          count(*) FILTER (WHERE posted_at >= now()-interval '7 days') new_this_week,
          round(avg((salary_min+salary_max)/2) FILTER (WHERE salary_currency='VND' AND NOT salary_negotiable))::bigint average_salary,
          count(*) FILTER (WHERE salary_currency='VND' AND NOT salary_negotiable AND salary_min IS NOT NULL AND salary_max IS NOT NULL) average_salary_sample_size,
          (SELECT max(last_success) FROM coverage) last_successful_scrape_at
        FROM open_jobs
    ), skill_counts AS (
        SELECT skill,count(DISTINCT id) job_count,
          count(DISTINCT id) FILTER (WHERE posted_at>=date_trunc('month',now())) curr,
          count(DISTINCT id) FILTER (WHERE posted_at>=date_trunc('month',now())-interval '1 month' AND posted_at<date_trunc('month',now())) prev
        FROM open_jobs CROSS JOIN LATERAL unnest(skills_required) skill
        WHERE posted_at>=now()-interval '90 days' GROUP BY skill
    ), skills AS (
        SELECT skill,job_count,row_number() OVER(ORDER BY job_count DESC,skill) demand_rank,
          round((curr-prev)*100.0/nullif(prev,0),1) mom_growth_pct FROM skill_counts ORDER BY demand_rank LIMIT 100
    )
    SELECT jsonb_build_object('schema_version',1,'normalizer_version','pilot-v1','day',report_day,
      'overview',(SELECT to_jsonb(o) FROM overview o),
      'segments',(SELECT jsonb_agg(to_jsonb(s) ORDER BY title,location) FROM segments s),
      'coverage',(SELECT jsonb_agg(to_jsonb(c) ORDER BY source) FROM coverage c),
      'skills',coalesce((SELECT jsonb_agg(to_jsonb(k) ORDER BY demand_rank) FROM skills k),'[]')),
      jsonb_build_object('observations',coalesce((SELECT jsonb_agg(to_jsonb(s) ORDER BY title,level,location,source,record_id) FROM samples s),'[]'),
        'jobs',coalesce((SELECT jsonb_agg(jsonb_build_array(id,platform,platform_job_id,company_id,title_normalized,job_level,
          location,skills_required,posted_at,expires_at,salary_min,salary_max,salary_currency,salary_negotiable)
          ORDER BY platform,platform_job_id) FROM open_jobs),'[]'))
    INTO report,lineage;
    fingerprint := encode(sha256(convert_to((report || lineage)::text,'UTF8')),'hex');
    INSERT INTO jobradar_private.report_versions(version,payload,inputs) VALUES(fingerprint,report,lineage)
      ON CONFLICT(version) DO NOTHING;
    GET DIAGNOSTICS inserted = ROW_COUNT;
    IF inserted=1 THEN
        INSERT INTO jobradar_private.report_pointer(singleton,version) VALUES(true,fingerprint)
        ON CONFLICT(singleton) DO UPDATE SET version=excluded.version;
    END IF;
    RETURN (SELECT version FROM jobradar_private.report_pointer WHERE singleton);
END $$;
REVOKE ALL ON FUNCTION jobradar_private.publish_report() FROM PUBLIC;

-- Only six aggregate segments, public coverage and KPIs leave the private schema.
CREATE OR REPLACE FUNCTION public.jobradar_report(requested_version text DEFAULT NULL)
RETURNS jsonb LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog AS $$
  SELECT r.payload || jsonb_build_object('dataset_version',r.version,'published_at',r.published_at)
  FROM jobradar_private.report_versions r
  WHERE r.version=coalesce(requested_version,(SELECT version FROM jobradar_private.report_pointer WHERE singleton))
$$;
REVOKE ALL ON FUNCTION public.jobradar_report(text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.jobradar_report(text) TO anon, authenticated;
