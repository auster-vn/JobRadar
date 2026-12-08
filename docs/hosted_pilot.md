# JobRadar pilot release

The hosted release uses Vercel, Render and the existing JobRadar Supabase database. The public report covers Backend Developer, Business Analyst and QA Engineer at Middle level in Ha Noi and Ho Chi Minh. Counts are job postings by board. A vacancy on two boards can contribute twice.

## Publish and reconcile

1. Run Alembic through `008_salary_market_sources`. On an installation with a manually edited salary view, the same migration replaces the view definition and preserves its privileges.
2. As the database operator, apply `scripts/hosted/cron_setup.sql`, `batch_manifest.sql` and `pilot_reports.sql`. Run `SELECT jobradar_private.publish_report()`, then apply `schedule_reports.sql`. Its three UTC checks follow the morning collection and catch late batches. The publisher can also run immediately after a manual correction.
3. Configure the frontend's server-side `REPORTS_SUPABASE_URL` and `REPORTS_PUBLISHABLE_KEY` with the public project URL and publishable key. Keep service-role and DB credentials out of the web project. The public RPC returns only aggregated data. Its optional argument is a 64-character dataset version.
4. Run `scripts/hosted/check_report.sql`. All six cohorts must agree with the archived observations. Compare the same version, filters and salary units on `/reports` and its CSV. The CSV endpoint requires a version and suppresses segments below three observations. Cold-start and ML values are excluded.
5. On Render, release the hosted commit to the existing free service. Check `/health/ready` and `/version`. Publish the same commit to Vercel, then check the dashboard, search, salary and report export on the official domain.

## Replay and recovery

The importer stores each normalized batch with its SHA-256 and normalizer version in `jobradar_private.batch_manifests`. This begins with the first batch applied after installation. The scraper verifies source host, dates and job identifiers before importing. Replay the original batch file with `psql -X -v ON_ERROR_STOP=1`. Duplicate IDs with different contents are rejected, and late records cannot overwrite newer observations. Keep private inputs on the database.

Each release keeps its segment observation IDs and normalized inputs in `jobradar_private.report_versions`. Publishing selects all inputs in one statement, then inserts the archive and updates its pointer in one transaction. Running the publisher twice on identical input leaves the version intact. To roll back a data release, verify the target by calling `public.jobradar_report(:version)` and change the single row in `jobradar_private.report_pointer` to that archived version in a transaction. Keep every version referenced by pilot users. The next fresh input can publish a new version. Pinned report links continue to address the original archive.

## Evaluation

Use `tests/load/pilot.js` on isolated staging with 10 then 25 requests per second for 15 minutes each. Supply `STAGING_URL` and `RATE`; record cold starts and real user measurements separately. Public aggregations count real open listings, with the latest complete batch per source. Three to nineteen salary observations are labelled as a small sample. The report shows age and completeness per source.

Before expanding, record the 14-day source SLA, independent source rights, costs, trial-team use in two different weeks, and a temporally held-out ML evaluation on new adequately sampled segments. Source rights and billing require owner evidence. Do not infer either from public listing availability or synthetic tests.
