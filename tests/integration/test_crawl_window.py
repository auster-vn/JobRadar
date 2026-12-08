from pathlib import Path

import asyncpg
import pytest

from api.core.config import get_settings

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
            for filename in ("crawl_queue.sql", "collector_routes.sql"):
                await db.execute((HOSTED / filename).read_text())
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
        finally:
            await transaction.rollback()
    finally:
        await db.close()
