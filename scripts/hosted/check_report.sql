-- Run on staging or production immediately after publishing, before the input changes.
WITH release AS (SELECT public.jobradar_report() AS doc), cohort AS (
  SELECT doc->>'dataset_version' AS version,s
  FROM release,jsonb_array_elements(doc->'segments') s
), observations AS (
  SELECT r.version,j->>'title' title,j->>'location' location,j->>'level' level,
    count(*) AS n,percentile_cont(0.5) WITHIN GROUP (ORDER BY (j->>'midpoint')::numeric)::bigint AS median
  FROM jobradar_private.report_versions r CROSS JOIN LATERAL jsonb_array_elements(r.inputs->'observations') j
  WHERE r.version=(SELECT doc->>'dataset_version' FROM release)
  GROUP BY r.version,j->>'title',j->>'location',j->>'level'
)
SELECT c.version,c.s->>'title' AS title,c.s->>'location' AS location,
  coalesce(o.n,0) AS n,o.median,
  coalesce(o.n,0)=(c.s->>'sample_size')::int AND
    (CASE WHEN o.n>=3 THEN o.median END) IS NOT DISTINCT FROM (c.s->>'median')::bigint AS agrees
FROM cohort c LEFT JOIN observations o ON o.version=c.version
  AND o.title=c.s->>'title' AND o.location=c.s->>'location' AND o.level=c.s->>'level'
ORDER BY title,location;
