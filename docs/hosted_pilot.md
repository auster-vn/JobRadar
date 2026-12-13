# JobRadar pilot release

The hosted release uses Vercel, Render and the existing JobRadar Supabase database. The public report covers Backend Developer, Business Analyst and QA Engineer at Middle level in Ha Noi and Ho Chi Minh. Counts are job postings by board. A vacancy on two boards can contribute twice.

## Publish and reconcile

1. Run Alembic through `008_salary_market_sources`. On an installation with a manually edited salary view, the same migration replaces the view definition and preserves its privileges.
2. As the database operator, apply `scripts/hosted/cron_setup.sql`, `batch_manifest.sql`, `crawl_queue.sql`, `collector_routes.sql` and `pilot_reports.sql`. Run `SELECT jobradar_private.publish_report()`, then apply `schedule_reports.sql`. Its three UTC checks follow the morning collection and catch late batches. The publisher can also run immediately after a manual correction.
3. Configure the frontend's server-side `REPORTS_SUPABASE_URL` and `REPORTS_PUBLISHABLE_KEY` with the public project URL and publishable key. Keep service-role and DB credentials out of the web project. The public RPC returns only aggregated data. Its optional argument is a 64-character dataset version.
4. Run `scripts/hosted/check_report.sql`. All six cohorts must agree with the archived observations. Compare the same version, filters and salary units on `/reports` and its CSV. The CSV endpoint requires a version and suppresses segments below three observations. Cold-start and ML values are excluded.
5. On Render, release the hosted commit to the existing free service. Check `/health/ready` and `/version`. Publish the same commit to Vercel, then check the dashboard, search, salary and report export on the official domain.

## Replay and recovery

The importer stores each normalized batch with its SHA-256 and normalizer version in `jobradar_private.batch_manifests`. This begins with the first batch applied after installation. The scraper verifies source host, dates and job identifiers before importing. Replay the original batch file with `psql -X -v ON_ERROR_STOP=1`. Duplicate IDs with different contents are rejected, and late records cannot overwrite newer observations. Keep private inputs on the database.

Each release keeps its segment observation IDs and normalized inputs in `jobradar_private.report_versions`. Publishing selects all inputs in one statement, then inserts the archive and updates its pointer in one transaction. Running the publisher twice on identical input leaves the version intact. To roll back a data release, verify the target by calling `public.jobradar_report(:version)` and change the single row in `jobradar_private.report_pointer` to that archived version in a transaction. Keep every version referenced by pilot users. The next fresh input can publish a new version. Pinned report links continue to address the original archive.

## Evaluation

The salary calculator reads the published cohort and returns its version for the six report segments. Other requests use the live API. Under the hosted configuration, scrape-age metrics include the three external collectors even when Celery is off.

Use `tests/load/pilot.js` on isolated staging with 10 then 25 requests per second for 15 minutes each. Supply `STAGING_URL` and `RATE`; record cold starts and real user measurements separately. Public aggregations count real open listings, with the latest complete batch per source. Three to nineteen salary observations are labelled as a small sample. The report shows the last nonempty successful import and the latest daily scan status per source. The SLA counts each source once per scheduled day. A completed page inside an unfinished scan does not close that day.

The [8 December load measurements](evidence/pilot_load_2026-12-08.json) record p50 and p95 for each route group, dropped iterations, response counts and the dataset version.

Before expanding, record the 14-day source SLA, independent source rights, costs, trial-team use in two different weeks, and a temporally held-out ML evaluation on new adequately sampled segments. Source rights and billing require owner evidence. Do not infer either from public listing availability or synthetic tests.

## Pilot teams and mobile measurements

Apply Alembic revision `009_pilot_measurements` for the hosted API. When Render provides its Git SHA, the hosted start command enables report reads and first-party metrics, and leaves the optional CV embedding worker off. CV skill extraction and deletion run synchronously. The self-hosted worker can be enabled separately.

Issue a private invitation after a real team agrees to participate. Run the following statement in the operator database session and give the resulting one-time display value directly to the team. The database stores only its digest. No invitation codes belong in Git, report URLs or telemetry.

```sql
WITH invitation AS MATERIALIZED (SELECT replace(gen_random_uuid()::text,'-','') AS code),
issued AS (INSERT INTO jobradar_private.pilot_teams(invite_hash)
  SELECT sha256(convert_to(code,'UTF8')) FROM invitation RETURNING id)
SELECT issued.id, invitation.code FROM issued CROSS JOIN invitation;
```

Teams enter the code under **Thử nghiệm theo đội** on the report. The browser keeps it for that tab session. The API verifies the segment and data version and counts a view, successful download, saved report or confirmed hiring use once per event ID. Repeated visits count toward query coverage, while activation and return count distinct teams. The 14-day SLA window includes only dates whose 30-hour deadline has passed. Treat a window with fewer than 14 tracked days per source as incomplete. Query `scripts/hosted/pilot_metrics.sql` for team activation, week-over-week returns, real use, mobile p75 and the source SLA. The frontend collects LCP, INP and CLS on the three public core routes, omits cookies from submissions, and honors Do Not Track and Global Privacy Control. Lab browser runs with WebDriver are excluded.

### Staging recovery exercise, 8 December 2026

The recovery exercise used the isolated PostgreSQL fixture from the pilot load test. The operator exported a 506,428-byte custom PostgreSQL dump and a separate roles dump without passwords. After stopping the source, the operator restored both into a newly initialized local cluster with a separate administrator. The database restore used one transaction and stopped on errors.

| Check on restored database | Observed result |
|---|---|
| Job and salary row counts | 254 jobs and 3,261 rows in the salary view, matching the source |
| Published version | `387273a577e41fc1ceafbfa66be7a5020be16f1dd3c7462028f237dcc1878722` |
| Published report and private inputs | SHA-256 matched before and after restore for both |
| Cohort reconciliation | All six sample counts and medians agreed with the archived observations |
| Dataset rollback | Closing one staging posting produced a second version. Pointing the restored database back to the original version returned the original report. The second version remained readable by its pinned version. |
| Permissions | The anonymous role could read the published aggregate and had no usage privilege on the private schema. |

The exercise covered the staging PostgreSQL data, dataset rollback and read grants. A managed Supabase recovery time and hosting-provider backup coverage still require a separate measurement.
