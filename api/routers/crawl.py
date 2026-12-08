import re
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Header, HTTPException
from sqlalchemy import text

from api.core.database import engine
from scripts.crawl_worker import drain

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
