-- Operator queries over team actions and anonymous browser metrics.
WITH reports AS (
  SELECT team_id,version,title,location,level,
    bool_or(event='view' AND enough_samples) AND
    bool_or(event IN ('save','export') AND enough_samples) AS activated
  FROM jobradar_private.pilot_events GROUP BY team_id,version,title,location,level
), teams AS (
  SELECT team_id,count(DISTINCT date_trunc('week',day::timestamp))
    FILTER(WHERE event='view' AND enough_samples) AS active_weeks,
    bool_or(event='used_for_hiring') AS used_for_hiring
  FROM jobradar_private.pilot_events GROUP BY team_id
)
SELECT (SELECT count(*) FROM jobradar_private.pilot_teams) AS enrolled,
  (SELECT count(DISTINCT team_id) FROM reports WHERE activated) AS activated,
  count(*) FILTER(WHERE active_weeks >= 2) AS returned_two_weeks,
  count(*) FILTER(WHERE used_for_hiring) AS used_for_hiring FROM teams;

SELECT count(*) AS report_views, count(*) FILTER (WHERE enough_samples) AS eligible_views,
  round(100.0 * count(*) FILTER (WHERE enough_samples) / nullif(count(*),0),1) AS eligible_pct
FROM jobradar_private.pilot_events WHERE event='view';

SELECT path,device,name,count(*) AS samples,percentile_cont(0.75) WITHIN GROUP(ORDER BY value) AS p75
FROM jobradar_private.web_vitals WHERE day >= (now() AT TIME ZONE 'Asia/Ho_Chi_Minh')::date-27
GROUP BY path,device,name ORDER BY path,device,name;

-- Use the scheduled local day of the claimed run. Give every due day its full 30 hours.
WITH cutoff AS (
  SELECT ((now() - interval '30 hours' - interval '7 hours 5 minutes')
    AT TIME ZONE 'Asia/Ho_Chi_Minh')::date AS last_day
), expected AS (
  SELECT last_day-i AS day,source,
    ((last_day-i+time '07:05') AT TIME ZONE 'Asia/Ho_Chi_Minh') + interval '30 hours' AS deadline
  FROM cutoff CROSS JOIN generate_series(0,13) i
  CROSS JOIN unnest(ARRAY['itviec','topcv','vietnamworks']) s(source)
)
SELECT e.source,count(*) AS due,count(*) FILTER (
    WHERE CASE WHEN scan.day IS NOT NULL
      THEN scan.status='completed' AND scan.updated_at<=e.deadline
      ELSE d.status='completed' AND b.status='completed' AND b.completed_at<=e.deadline END
  ) AS completed_within_30h,
  count(*) FILTER (WHERE scan.day IS NOT NULL OR d.attempt IS NOT NULL) AS tracked_days
FROM expected e LEFT JOIN jobradar_private.crawl_scans scan USING(day,source)
LEFT JOIN jobradar_private.daily_scrapes d ON d.day=e.day AND d.source=e.source
LEFT JOIN public.scrape_batches b ON b.id=d.attempt AND b.platform=e.source
GROUP BY e.source ORDER BY e.source;
