from datetime import UTC, datetime, timedelta
from pathlib import Path

import asyncpg
import pytest

from api.core.config import get_settings
from scripts.crawl_worker import result_sql

HOSTED = Path(__file__).resolve().parents[2] / "scripts" / "hosted"


@pytest.mark.integration
@pytest.mark.asyncio(loop_scope="module")
async def test_crawl_window_and_scoped_claims() -> None:
    dsn = get_settings().database_url.replace("postgresql+asyncpg:", "postgresql:", 1)
    db = await asyncpg.connect(dsn)
    try:
        transaction = db.transaction()
        await transaction.start()
        try:
            # The CI database lacks the Supabase Vault. All fixture objects roll back.
            await db.execute("""
                CREATE SCHEMA IF NOT EXISTS extensions;
                CREATE SCHEMA IF NOT EXISTS vault;
                CREATE EXTENSION IF NOT EXISTS pgcrypto WITH SCHEMA extensions;
                ALTER EXTENSION pgcrypto SET SCHEMA extensions;
                DO $$ BEGIN
                  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='anon') THEN
                    CREATE ROLE anon;
                  END IF;
                  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='authenticated') THEN
                    CREATE ROLE authenticated;
                  END IF;
                END $$;
                CREATE TABLE vault.secrets(name text, decrypted_secret text);
                INSERT INTO vault.secrets VALUES ('jobradar_crawl_worker_key','fixture-only');
                CREATE VIEW vault.decrypted_secrets AS SELECT * FROM vault.secrets;
            """)
            for filename in ("crawl_queue.sql", "collector_routes.sql", "batch_manifest.sql"):
                await db.execute((HOSTED / filename).read_text())
            await db.execute("""
                WITH raw AS (
                  INSERT INTO public.raw_jobs(platform,platform_job_id,scraped_at,processed)
                  VALUES ('topcv','window-card-fixture',now(),true) RETURNING id
                ), company AS (
                  INSERT INTO public.companies(name,name_normalized)
                  VALUES ('Window fixture','window-card-fixture') RETURNING id
                )
                INSERT INTO public.jobs
                  (platform,platform_job_id,title,raw_job_id,company_id,expires_at)
                SELECT 'topcv','window-card-fixture','Developer',raw.id,company.id,
                  now()+interval '1 day' FROM raw,company;
                INSERT INTO jobradar_private.batch_manifests
                  (batch_id,source,normalizer,payload_sha256,payload)
                SELECT gen_random_uuid(),'topcv','it-crawl-v2','fixture',jsonb_build_object(
                  'scheduled_day','2060-03-01','started',stamp,'rows',jsonb_build_array(
                    jsonb_build_object('platform_job_id','window-card-fixture',
                      'listing_signature',sig,'expires_at',now()+interval '1 day')))
                FROM (VALUES(now()-interval '1 hour','older'),(now(),'current')) history(stamp,sig);
            """)
            cards = "SELECT * FROM jobradar_private.crawl_verified_cards('topcv',$1)"
            assert await db.fetchval(cards, "2060-03-01") == "current"
            assert not await db.fetch(cards, "2060-03-02")
            await db.execute(
                "UPDATE public.jobs SET is_active=false WHERE platform='topcv' "
                "AND platform_job_id='window-card-fixture'"
            )
            assert not await db.fetch(cards, "2060-03-01")
            await db.execute("""
                INSERT INTO jobradar_private.crawl_scans(day,source,status,next_try,cursor_state)
                VALUES ('2060-03-01','topcv','retry','2060-03-02 15:00+07','{"page":9}'),
                       ('2060-03-02','topcv','queued','2060-03-02 07:05+07','{"page":1}');
            """)
            query = """
                SELECT day::text AS day, ready_at='2060-03-02 15:00+07' AS cooldown
                FROM jobradar_private.crawl_work_state('topcv','python',$1::text::timestamptz)
            """
            for clock, expected in (
                ("2060-03-02 00:01+07", "2060-03-01"),
                ("2060-03-02 07:15+07", "2060-03-01"),
                ("2060-03-02 13:04:59+07", "2060-03-01"),
                ("2060-03-02 13:05+07", "2060-03-02"),
            ):
                row = await db.fetchrow(query, clock)
                assert row["day"] == expected and row["cooldown"]
            assert await db.fetchval("SELECT jobradar_private.start_crawl()") == 3
            assert await db.fetchval("SELECT jobradar_private.start_crawl()") == 0
            assert await db.fetchval("""
                SELECT jobradar_private.collector_key_day(jobradar_private.collector_ticket())
                       = (now() AT TIME ZONE 'Asia/Ho_Chi_Minh')::date
            """)
            assert await db.fetchval("SELECT jobradar_private.collector_key_day('invalid')") is None
            assert not await db.fetchval("""
                SELECT EXISTS (SELECT FROM jobradar_private.claim_routed_crawl('topcv','python',
                       (now() AT TIME ZONE 'Asia/Ho_Chi_Minh')::date-1))
            """)
            claim = (
                "SELECT EXISTS (SELECT FROM jobradar_private.claim_routed_crawl('topcv','python'))"
            )
            assert await db.fetchval(claim)
            assert not await db.fetchval(claim)
            attempt = await db.fetchval(
                "SELECT attempt FROM jobradar_private.crawl_scans WHERE source='topcv' "
                "AND status='running'"
            )
            started = datetime.now(UTC)
            row = {
                "platform_job_id": "checkpoint-fixture",
                "title": "Python Developer",
                "company_key": "checkpoint-fixture",
                "company_name": "Checkpoint fixture",
                "source_url": "https://www.topcv.vn/viec-lam/python/42.html",
                "location": ["Ha Noi"],
                "skills": ["Python"],
                "salary_negotiable": False,
                "posted_at": (started - timedelta(days=1)).isoformat(),
                "expires_at": (started + timedelta(days=7)).isoformat(),
            }
            progress = {
                "cursor": {"page": 1, "pending": [{"platform_job_id": "43"}]},
                "pages_read": 0,
                "done": False,
                "rows": [row],
                "counts": {"examined": 2, "unverified": 0, "unavailable": 0, "ineligible": 0},
            }
            statement = (
                result_sql(
                    {"attempt": attempt, "source": "topcv", "started_at": started},
                    progress,
                    ("retry", "http_429", 900),
                )
                .removeprefix("BEGIN;")
                .removesuffix("COMMIT;")
            )
            await db.execute(statement)
            with pytest.raises(asyncpg.RaiseError, match="stale crawl lease"):
                async with db.transaction():
                    await db.execute(statement)
            assert await db.fetchval(
                "SELECT status='partial' AND errors=1 AND jobs_new=1 "
                "FROM public.scrape_batches WHERE id=$1",
                attempt,
            )
            assert await db.fetchval(
                "SELECT status='retry' AND examined=2 AND observations=1 AND jobs_new=1 "
                "AND pages_read=0 AND cursor_state#>>'{pending,0,platform_job_id}'='43' "
                "FROM jobradar_private.crawl_scans WHERE source='topcv' AND day="
                "(now() AT TIME ZONE 'Asia/Ho_Chi_Minh')::date"
            )
            assert not await db.fetchval(claim)
            assert await db.fetchval(
                "SELECT request_interval_seconds=20 AND next_try>=now()+interval '900 seconds' "
                "FROM jobradar_private.crawl_scans WHERE source='topcv' AND day="
                "(now() AT TIME ZONE 'Asia/Ho_Chi_Minh')::date"
            )
        finally:
            await transaction.rollback()
    finally:
        await db.close()
