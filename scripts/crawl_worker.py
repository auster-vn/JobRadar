"""Process durable crawl leases through the same importer used for daily job batches."""

import asyncio
import base64
import json
import logging
import time
import uuid
from contextlib import suppress
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any

import httpx
from sqlalchemy import text

from api.core.config import get_settings
from api.core.database import engine
from scrapers.common.http_client import EthicalHttpClient, RobotsDeniedError
from scripts.crawl_pages import DETAILS_PER_SLICE, DetailInterrupted, ListingChanged, collect_slice

BOARDS = ("itviec", "topcv", "vietnamworks")
PYTHON_BOARDS = ("itviec", "topcv")
HOSTED = Path(__file__).with_name("hosted")
LOG = logging.getLogger(__name__)


def encoded(value: object) -> str:
    return base64.b64encode(json.dumps(value, ensure_ascii=False).encode()).decode()


def error_state(error: Exception) -> tuple[str, str, int]:
    if isinstance(error, RobotsDeniedError):
        return "blocked", "robots_denied_or_unavailable", 0
    if isinstance(error, httpx.HTTPStatusError):
        code = error.response.status_code
        if code in (401, 403, 451):
            return "blocked", f"http_{code}", 0
        delay = 900
        header = error.response.headers.get("retry-after", "")
        if header.isdecimal() and len(header) < 10:
            delay = max(delay, int(header))
        elif header:
            with suppress(ValueError, OverflowError, TypeError):
                delay = max(
                    delay,
                    int((parsedate_to_datetime(header) - datetime.now(UTC)).total_seconds()) + 1,
                )
        return "retry", f"http_{code}", delay
    if isinstance(error, ListingChanged):
        return "failed", str(error), 0
    if isinstance(error, ValueError):
        return "failed", "source_payload_changed", 0
    return "retry", "source_unavailable", 300


def result_sql(
    claim: dict[str, Any],
    result: dict[str, Any] | None,
    failure: tuple[str, str, int] | None = None,
) -> str:
    attempt = str(uuid.UUID(str(claim["attempt"])))
    board = str(claim["source"])
    if board not in BOARDS:
        raise ValueError("Unknown source")
    table = "jobradar_private.crawl_scans"
    guard = f"""DO $guard$ BEGIN IF NOT EXISTS
        (SELECT FROM {table} WHERE attempt='{attempt}' AND status='running' AND source='{board}'
        FOR UPDATE)
        THEN RAISE EXCEPTION 'stale crawl lease'; END IF; END $guard$;"""
    body = ""
    if result is not None:
        started = str(claim["started_at"])
        batch = {
            "id": attempt,
            "source": board,
            "started": started,
            "errors": int(failure is not None),
            "normalizer": "it-crawl-v2",
            "feature_version": "signals-v2",
            "counts": result["counts"],
            "rows": result["rows"],
        }
        scheduled_day = claim.get("scheduled_day") or claim.get("cursor_state", {}).get(
            "scheduled_day"
        )
        if scheduled_day is not None:
            batch["scheduled_day"] = str(scheduled_day)
        sql = (HOSTED / "apply_job_batch.sql").read_text().strip()
        body = (
            sql.removeprefix("BEGIN;")
            .removesuffix("COMMIT;")
            .replace("ENCODED_JOB_BATCH", encoded(batch))
        )
        meta = encoded({k: v for k, v in result.items() if k != "rows"})
        body += (
            (HOSTED / "checkpoint_slice.sql")
            .read_text()
            .replace("CLAIM_UUID", attempt)
            .replace("ENCODED_RESULT", meta)
        )
    if failure:
        status, reason, delay = failure
        # All source-derived values are passed as data, including errors.
        meta = encoded({"status": status, "reason": reason, "delay": delay})
        body += (
            (HOSTED / "fail_slice.sql")
            .read_text()
            .replace("CLAIM_UUID", attempt)
            .replace("ENCODED_RESULT", meta)
        )
    elif result is not None:
        body += (
            (HOSTED / "finish_slice.sql")
            .read_text()
            .replace("CLAIM_UUID", attempt)
            .replace("PAGE_DONE", "true" if result["done"] else "false")
        )
    else:
        raise ValueError("Missing crawl outcome")
    return "BEGIN;\n" + guard + "\n" + body + "\nCOMMIT;"


async def collect_outcome(
    claim: dict[str, Any],
    client: EthicalHttpClient,
    *,
    detail_limit: int = DETAILS_PER_SLICE,
    timeout_seconds: int = 100,
) -> tuple[dict[str, Any] | None, tuple[str, str, int] | None]:
    try:
        result = await collect_slice(
            claim["source"],
            claim["cursor_state"],
            client,
            detail_limit=detail_limit,
            deadline=asyncio.get_running_loop().time() + timeout_seconds,
        )
    except DetailInterrupted as exc:
        return exc.checkpoint, error_state(exc.error)
    except Exception as exc:
        return None, error_state(exc)
    return result, None


async def process(claim: dict[str, Any], client: EthicalHttpClient) -> str:
    result, failure = await collect_outcome(claim, client)
    return result_sql(claim, result, failure)


async def commit_result(statement: str) -> None:
    async with engine.connect() as conn:
        raw = await conn.get_raw_connection()
        driver = raw.driver_connection
        if driver is None:
            raise RuntimeError("Database connection unavailable")
        async with driver.transaction():
            await driver.execute(statement.removeprefix("BEGIN;").removesuffix("COMMIT;"))


async def run_board(board: str) -> None:
    deadline = time.monotonic() + 100
    async with EthicalHttpClient(
        get_settings().scraper_user_agent, cache_ttl_seconds=120
    ) as client:
        while time.monotonic() < deadline:
            async with engine.begin() as conn:
                claimed = await conn.execute(
                    text("SELECT * FROM jobradar_private.claim_crawl(:board)"),
                    {"board": board},
                )
                row = claimed.mappings().first()
            if not row:
                return
            statement = await process(dict(row), client)
            await commit_result(statement)


async def drain() -> None:
    try:
        await run_board("vietnamworks")
    except Exception as exc:
        LOG.error("Crawl worker vietnamworks ended with %s", type(exc).__name__)
