import re
from datetime import date
from typing import Annotated, Any, Literal
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Header, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import text

from api.core.database import engine
from scripts.crawl_worker import PYTHON_BOARDS, commit_result, drain, result_sql
from scripts.daily_it_ingestion import HOSTS

router = APIRouter()


@router.post("/api/crawl/continue", status_code=202, include_in_schema=False)
async def continue_crawl(
    background: BackgroundTasks, key: Annotated[str, Header(alias="X-JobRadar-Worker-Key")] = ""
) -> dict[str, str]:
    if not re.fullmatch(r"[a-f0-9]{64}", key):
        raise HTTPException(401)
    async with engine.connect() as conn:
        ok = await conn.scalar(
            text("""SELECT EXISTS (SELECT FROM vault.decrypted_secrets
            WHERE name='jobradar_crawl_worker_key' AND extensions.digest(decrypted_secret,'sha256')=
            extensions.digest(CAST(:key AS text),'sha256'))"""),
            {"key": key},
        )
    if not ok:
        raise HTTPException(401)
    background.add_task(drain)
    return {"status": "accepted"}


async def authenticate_collector(source: str, key: str) -> date:
    if source not in PYTHON_BOARDS or not re.fullmatch(r"[a-f0-9]{64}", key):
        raise HTTPException(401)
    async with engine.connect() as conn:
        day = await conn.scalar(
            text("SELECT jobradar_private.collector_key_day(:key)"), {"key": key}
        )
    if not isinstance(day, date):
        raise HTTPException(401)
    return day


CollectorKey = Annotated[str, Header(alias="X-JobRadar-Collector-Key")]


@router.post("/api/crawl/worker/{source}/claim", include_in_schema=False)
async def claim_work(source: str, key: CollectorKey = "") -> dict[str, Any]:
    day = await authenticate_collector(source, key)
    async with engine.begin() as conn:
        result = await conn.execute(
            text("SELECT * FROM jobradar_private.claim_routed_crawl(:board,'python',:day)"),
            {"board": source, "day": day},
        )
        row = result.mappings().first()
        if row:
            claim = dict(row)
            cursor = claim["cursor_state"]
            if "pending" not in cursor and "scheduled_day" in cursor:
                seen = await conn.scalars(
                    text("SELECT * FROM jobradar_private.crawl_verified_cards(:board,:scan_day)"),
                    {"board": source, "scan_day": cursor["scheduled_day"]},
                )
                cursor["verified_signatures"] = list(seen)
            return {"claim": claim, "supports_interrupted_slice": True}
        state = await conn.execute(
            text("""SELECT status,wait_seconds FROM (
              SELECT 0 priority,status,
                ceil(extract(epoch from ready_at-now()))::integer AS wait_seconds
              FROM jobradar_private.crawl_work_state(:board,'python') WHERE day<=:day
              UNION ALL SELECT 1,status,0 FROM jobradar_private.crawl_scans
              WHERE source=:board AND day=:day
                AND status IN ('completed','partial','blocked','failed')
            ) states ORDER BY priority LIMIT 1"""),
            {"board": source, "day": day},
        )
        idle = state.mappings().first()
    return dict(idle) if idle else {"status": "not_started"}


class Counters(BaseModel):
    examined: int = Field(ge=0, le=200)
    unverified: int = Field(ge=0, le=200)
    ineligible: int = Field(ge=0, le=200)
    unavailable: int = Field(ge=0, le=200)
    duplicates: int = Field(default=0, ge=0, le=200)


class SliceResult(BaseModel):
    rows: list[dict[str, Any]] = Field(max_length=8)
    cursor: dict[str, Any]
    done: bool
    pages_read: int = Field(ge=0, le=1)
    counts: Counters


class Receipt(BaseModel):
    attempt: UUID
    result: SliceResult | None = None
    failure: tuple[Literal["retry", "blocked", "failed"], str, int] | None = None


@router.post("/api/crawl/worker/{source}/finish", include_in_schema=False)
async def finish_work(source: str, request: Request, key: CollectorKey = "") -> dict[str, str]:
    day = await authenticate_collector(source, key)
    body = bytearray()
    async for part in request.stream():
        if len(body) + len(part) > 750_000:
            raise HTTPException(413)
        body.extend(part)
    try:
        receipt = Receipt.model_validate_json(body)
    except ValueError as exc:
        raise HTTPException(422, "Invalid receipt") from exc
    if receipt.result is None and receipt.failure is None:
        raise HTTPException(422, "Missing outcome")
    if receipt.result and receipt.failure:
        pending = receipt.result.cursor.get("pending")
        if (
            receipt.result.done
            or receipt.result.pages_read
            or not isinstance(pending, list)
            or not pending
        ):
            raise HTTPException(422, "Interrupted page must retain the pending detail")

    if receipt.failure and (
        not re.fullmatch(r"[a-z0-9_]{1,80}", receipt.failure[1])
        or not 0 <= receipt.failure[2] <= 2147483647
    ):
        raise HTTPException(422, "Invalid failure")
    if receipt.result:
        result = receipt.result
        if not isinstance(result.cursor.get("page"), int) or result.cursor["page"] < 1:
            raise HTTPException(422, "Invalid cursor")
        for job in result.rows:
            url = urlsplit(str(job.get("source_url", "")))
            if (
                url.scheme != "https"
                or url.netloc != HOSTS[source]
                or not job.get("platform_job_id")
            ):
                raise HTTPException(422, "Invalid source record")
    async with engine.connect() as conn:
        selected = await conn.execute(
            text("""SELECT attempt,source,day::text AS scheduled_day,updated_at AS started_at
            FROM jobradar_private.crawl_scans WHERE attempt=:id AND source=:board AND day<=:day
            AND status='running' AND runner='python'"""),
            {"id": receipt.attempt, "board": source, "day": day},
        )
        row = selected.mappings().first()
    if not row:
        raise HTTPException(409, "Lease is no longer current")
    statement = result_sql(
        dict(row), receipt.result.model_dump() if receipt.result else None, receipt.failure
    )
    try:
        await commit_result(statement)
    except Exception as exc:
        if getattr(exc, "sqlstate", None) == "P0001" and "stale crawl lease" in str(exc):
            raise HTTPException(409, "Lease is no longer current") from exc
        raise
    return {"status": "committed"}
