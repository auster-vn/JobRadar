from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import RowMapping, text
from sqlalchemy.ext.asyncio import AsyncSession

from api.core.config import get_settings
from api.core.database import get_session
from api.schemas.jobs import SalaryBand
from api.schemas.salary import SalaryPredictionRequest, SalaryPredictionResponse
from api.services.salary_model import request_published_salary_model

router = APIRouter(prefix="/api/salary", tags=["salary"])
Session = Annotated[AsyncSession, Depends(get_session)]


async def _market_sample(payload: SalaryPredictionRequest, session: AsyncSession) -> RowMapping:
    title = payload.title.strip().casefold()
    city = payload.location.strip().casefold()
    if (
        get_settings().enable_published_reports
        and payload.level == "mid"
        and title in {"backend developer", "business analyst", "qa engineer"}
        and city in {"ha noi", "ho chi minh"}
    ):
        result = await session.execute(
            text("""
                SELECT doc->>'dataset_version' AS dataset_version, s.*
                FROM (SELECT public.jobradar_report(NULL) AS doc) report
                CROSS JOIN LATERAL jsonb_to_recordset(doc->'segments') AS s(
                    title text, location text, level text, sample_size int, p25 bigint,
                    median bigint, p75 bigint, sources text[], period_start date, period_end date)
                WHERE lower(s.title)=:title AND lower(s.location)=:city AND s.level=:level
            """),
            {"title": title, "city": city, "level": payload.level},
        )
        published = result.mappings().one_or_none()
        if published is None:
            raise HTTPException(503, "No published salary segment")
        return published

    return (
        (
            await session.execute(
                text(
                    """
                WITH comparable AS (
                  SELECT source, source_snapshot_date, CASE
                    WHEN salary_min IS NOT NULL AND salary_max IS NOT NULL
                      THEN (salary_min + salary_max) / 2
                    ELSE coalesce(salary_min, salary_max)
                  END AS midpoint
                  FROM salary_market_data
                  WHERE true
                    AND lower(title_normalized) = lower(trim(cast(:title as text)))
                    AND job_level = cast(:level as text)
                    AND lower(location) = lower(trim(cast(:location as text)))
                    AND (salary_min IS NOT NULL OR salary_max IS NOT NULL)
                    AND (
                      (is_live AND source_snapshot_date >= current_date - interval '6 months')
                      OR (
                        NOT is_live
                        AND source_snapshot_date >= current_date - interval '24 months'
                      )
                    )
                )
                SELECT count(*)::int AS sample_size,
                  percentile_cont(0.25) within group (order by midpoint)::bigint AS p25,
                  percentile_cont(0.50) within group (order by midpoint)::bigint AS median,
                  percentile_cont(0.75) within group (order by midpoint)::bigint AS p75,
                  array_agg(distinct source order by source) AS sources,
                  min(source_snapshot_date) AS period_start,
                  max(source_snapshot_date) AS period_end
                FROM comparable WHERE midpoint BETWEEN 1000000 AND 200000000
                """
                ),
                {"title": payload.title, "level": payload.level, "location": payload.location},
            )
        )
        .mappings()
        .one()
    )


@router.post("/predict", response_model=SalaryPredictionResponse)
async def predict_salary(
    payload: SalaryPredictionRequest, session: Session
) -> SalaryPredictionResponse:
    row = await _market_sample(payload, session)
    sample_size = row["sample_size"] or 0
    if sample_size >= 3 and row["median"]:
        return SalaryPredictionResponse(
            salary_estimate=row["median"],
            salary_p25=row["p25"],
            salary_p75=row["p75"],
            sample_size=sample_size,
            source="market_quantiles",
            dataset_version=row.get("dataset_version"),
            sources=row["sources"] or [],
            period_start=row["period_start"],
            period_end=row["period_end"],
        )
    model_prediction = await request_published_salary_model(payload)
    if model_prediction is not None:
        return SalaryPredictionResponse(
            **model_prediction,
            sample_size=sample_size,
            source="published_salary_model",
            sources=row["sources"] or [],
            period_start=row["period_start"],
            period_end=row["period_end"],
            dataset_version=row.get("dataset_version"),
        )
    level_base = {
        "intern": 8_000_000,
        "fresher": 12_000_000,
        "junior": 18_000_000,
        "mid": 30_000_000,
        "senior": 45_000_000,
        "lead": 60_000_000,
        "manager": 70_000_000,
        "director": 90_000_000,
    }.get(payload.level, 30_000_000)
    experience_adjustment = min(payload.experience_years, 15) * 1_200_000
    estimate = int(level_base + experience_adjustment)
    return SalaryPredictionResponse(
        salary_estimate=estimate,
        salary_p25=int(estimate * 0.8),
        salary_p75=int(estimate * 1.2),
        sample_size=sample_size,
        source="cold_start_fallback",
        sources=row["sources"] or [],
        period_start=row["period_start"],
        period_end=row["period_end"],
        dataset_version=row.get("dataset_version"),
    )


@router.get("/bands", response_model=list[SalaryBand])
async def salary_bands(
    session: Session,
    title: Annotated[str | None, Query(max_length=200)] = None,
    level: str | None = None,
    location: str | None = None,
) -> list[SalaryBand]:
    rows = await session.execute(
        text(
            """
            WITH disclosed AS (
              SELECT title_normalized, job_level, location, source, source_snapshot_date,
                CASE
                  WHEN salary_min IS NOT NULL AND salary_max IS NOT NULL
                    THEN (salary_min + salary_max) / 2
                  ELSE coalesce(salary_min, salary_max)
                END AS midpoint
              FROM salary_market_data
              WHERE (salary_min IS NOT NULL OR salary_max IS NOT NULL)
                AND (
                  cast(:title as text) IS NULL
                  OR title_normalized ILIKE '%' || cast(:title as text) || '%'
                )
                AND (cast(:level as text) IS NULL OR job_level = cast(:level as text))
                AND (
                  cast(:location as text) IS NULL
                  OR location ILIKE '%' || cast(:location as text) || '%'
                )
                AND (
                  (is_live AND source_snapshot_date >= current_date - interval '6 months')
                  OR (
                    NOT is_live
                    AND source_snapshot_date >= current_date - interval '24 months'
                  )
                )
            )
            SELECT title_normalized AS title, job_level AS level, location, count(*) AS sample_size,
              percentile_cont(0.25) within group (order by midpoint)::bigint AS p25,
              percentile_cont(0.50) within group (order by midpoint)::bigint AS median,
              percentile_cont(0.75) within group (order by midpoint)::bigint AS p75,
              array_agg(distinct source order by source) AS sources,
              min(source_snapshot_date) AS period_start,
              max(source_snapshot_date) AS period_end
            FROM disclosed WHERE midpoint BETWEEN 1000000 AND 200000000
            GROUP BY title_normalized, job_level, location HAVING count(*) >= 3
            ORDER BY sample_size DESC LIMIT 50
            """
        ),
        {"title": title, "level": level, "location": location},
    )
    return [SalaryBand.model_validate(dict(row)) for row in rows.mappings()]


@router.get("/benchmark/{title}")
async def salary_benchmark(
    title: str,
    session: Session,
    level: str | None = None,
    location: str | None = None,
) -> dict[str, object]:
    rows = await session.execute(
        text(
            """
            SELECT job_level AS level, location,
              count(*)::int AS sample_size,
              percentile_cont(0.25) WITHIN GROUP (
                ORDER BY coalesce((salary_min + salary_max) / 2, salary_min, salary_max)
              )::bigint AS p25,
              percentile_cont(0.5) WITHIN GROUP (
                ORDER BY coalesce((salary_min + salary_max) / 2, salary_min, salary_max)
              )::bigint AS median,
              percentile_cont(0.75) WITHIN GROUP (
                ORDER BY coalesce((salary_min + salary_max) / 2, salary_min, salary_max)
              )::bigint AS p75,
              array_agg(distinct source order by source) AS sources,
              min(source_snapshot_date) AS period_start,
              max(source_snapshot_date) AS period_end
            FROM salary_market_data
            WHERE lower(title_normalized) = lower(trim(cast(:title AS text)))
              AND (salary_min IS NOT NULL OR salary_max IS NOT NULL)
              AND (cast(:level AS text) IS NULL OR job_level = cast(:level AS text))
              AND (
                cast(:location AS text) IS NULL
                OR lower(location) = lower(trim(cast(:location AS text)))
              )
              AND (
                (is_live AND source_snapshot_date >= current_date - interval '6 months')
                OR (
                  NOT is_live
                  AND source_snapshot_date >= current_date - interval '24 months'
                )
              )
            GROUP BY job_level, location
            HAVING count(*) >= 3
            ORDER BY sample_size DESC
            """
        ),
        {"title": title, "level": level, "location": location},
    )
    return {"title": title, "currency": "VND", "segments": [dict(row) for row in rows.mappings()]}
