"""Exercise the optional hosted report schema inside a rollback-only transaction."""

from pathlib import Path

import asyncpg
import pytest

from api.core.config import get_settings

SCRIPTS = Path("scripts/hosted")


@pytest.mark.integration
async def test_report_quality_and_immutable_lineage() -> None:
    db = await asyncpg.connect(get_settings().database_url.replace("+asyncpg", ""))
    tx = db.transaction()
    await tx.start()
    try:
        await db.execute("""
        DO $$ BEGIN
          IF NOT EXISTS(SELECT FROM pg_roles WHERE rolname='anon') THEN CREATE ROLE anon; END IF;
          IF NOT EXISTS(SELECT FROM pg_roles WHERE rolname='authenticated')
            THEN CREATE ROLE authenticated; END IF;
        END $$;
        """)
        await db.execute((SCRIPTS / "crawl_queue.sql").read_text().split("DO $$")[0])
        await db.execute("""ALTER TABLE jobradar_private.crawl_scans
          ADD COLUMN IF NOT EXISTS duplicates_skipped int DEFAULT 0""")
        for name in ["quality_v2.sql", "pilot_reports.sql"]:
            await db.execute((SCRIPTS / name).read_text())
        await db.execute("""
          WITH c AS (INSERT INTO companies(name,name_normalized)
             VALUES('Market QA','market-qa-test') RETURNING id)
          INSERT INTO jobs(platform,platform_job_id,company_id,title,title_normalized,
           job_level,location,salary_min,salary_max,posted_at,expires_at)
          SELECT 'topcv','market-'||i,c.id,'Middle QA','QA Engineer','mid',ARRAY['Ha Noi'],
           CASE WHEN i<4 THEN 10000000 END,20000000,now()-interval '1 day',now()+interval '1 day'
          FROM c CROSS JOIN generate_series(1,4) i;
        """)
        publish = "SELECT jobradar_private.publish_report()"
        version = await db.fetchval(publish)
        assert await db.fetchval(publish) == version
        sample = """SELECT (s->>'sample_size')::int FROM
          jsonb_array_elements(public.jobradar_report($1)->'recent_segments') s
          WHERE s->>'location'='Ha Noi' AND s->>'title'='QA Engineer'"""
        assert await db.fetchval(sample, version) == 3
        await db.execute("UPDATE jobs SET salary_min=NULL WHERE platform_job_id='market-2'")
        new = await db.fetchval(publish)
        assert new != version and await db.fetchval(sample, new) == 2
        assert await db.fetchval(sample, version) == 3
        assert (
            await db.fetchval("""SELECT count(*) FROM jobradar_private.job_versions v
           JOIN jobs j ON v.job_id=j.id WHERE j.platform_job_id='market-2'""")
            == 2
        )
    finally:
        await tx.rollback()
        await db.close()
