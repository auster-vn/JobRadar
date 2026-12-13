import hashlib
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field, FiniteFloat
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from api.core.config import get_settings
from api.core.database import get_session

router = APIRouter(prefix="/api/pilot", tags=["pilot"])
Session = Annotated[AsyncSession, Depends(get_session)]


class Vital(BaseModel):
    id: str = Field(pattern=r"^[A-Za-z0-9_-]{8,80}$")
    name: Literal["LCP", "INP", "CLS"]
    path: Literal["/", "/jobs", "/salary"]
    device: Literal["mobile", "desktop"]
    value: Annotated[FiniteFloat, Field(ge=0, le=3600000)]


class TeamEvent(BaseModel):
    event_id: UUID
    code: str = Field(pattern=r"^[a-f0-9]{32}$")
    event: Literal["view", "export", "save", "used_for_hiring"]
    version: str = Field(pattern=r"^[a-f0-9]{64}$")
    title: Literal["Backend Developer", "Business Analyst", "QA Engineer"]
    location: Literal["Ha Noi", "Ho Chi Minh"]
    level: Literal["mid"]
    horizon: Literal["history", "recent"] = "history"


@router.post("/vitals", status_code=204)
async def record_vital(payload: Vital, session: Session) -> Response:
    if not get_settings().enable_pilot_measurements:
        return Response(status_code=204)
    await session.execute(
        text("""
            INSERT INTO jobradar_private.web_vitals(day,metric_id,name,path,device,value)
            VALUES((now() AT TIME ZONE 'Asia/Ho_Chi_Minh')::date,:id,:name,:path,:device,:value)
            ON CONFLICT(day,metric_id,name) DO UPDATE SET value=excluded.value
        """),
        payload.model_dump(),
    )
    await session.commit()
    return Response(status_code=204)


@router.post("/event", status_code=204)
async def record_team_event(payload: TeamEvent, session: Session) -> Response:
    if not get_settings().enable_pilot_measurements:
        raise HTTPException(503, "Pilot measurements unavailable")
    params = payload.model_dump(exclude={"code"})
    params["digest"] = hashlib.sha256(payload.code.encode()).digest()
    team = await session.scalar(
        text("SELECT id FROM jobradar_private.pilot_teams WHERE invite_hash=:digest"), params
    )
    if team is None:
        raise HTTPException(403, "Invalid team code")
    params["team"] = team
    size = await session.scalar(
        text("""
            SELECT (s->>'sample_size')::int FROM jobradar_private.report_versions r,
              jsonb_array_elements(CASE WHEN :horizon='recent'
                THEN r.payload->'recent_segments' ELSE r.payload->'segments' END) s
            WHERE r.version=:version AND s->>'title'=:title AND s->>'location'=:location
              AND s->>'level'=:level
        """),
        params,
    )
    if size is None or (payload.event == "export" and size < 3):
        raise HTTPException(422, "Unavailable report")
    params["eligible"] = size >= 3
    await session.execute(
        text("""
            INSERT INTO jobradar_private.pilot_events(
              team_id,event_id,day,event,version,title,location,level,enough_samples)
            VALUES(:team,:event_id,(now() AT TIME ZONE 'Asia/Ho_Chi_Minh')::date,
                :event,:version,:title,:location,:level,:eligible) ON CONFLICT DO NOTHING
        """),
        params,
    )
    await session.commit()
    return Response(status_code=204)
