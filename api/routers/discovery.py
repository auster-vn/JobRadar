import re
from collections import Counter
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import ColumnElement, String, case, distinct, func, literal, select, union_all
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import contains_eager, load_only

from api.core.database import get_session
from api.models import Company, Job
from api.schemas.jobs import JobSummary
from api.services.job_discovery import fold_column, fold_query, open_job_filters

router = APIRouter(prefix="/api/discovery", tags=["jobs"])
Session = Annotated[AsyncSession, Depends(get_session)]
Term = Annotated[str, Query(max_length=200)]
Filter = Annotated[str | None, Query(max_length=100)]
BOARDS = ("itviec", "topcv", "vietnamworks")


class Suggestion(BaseModel):
    term: str
    kind: Literal["skill", "role", "company"]
    jobs: int


class Recommendation(BaseModel):
    job: JobSummary
    reason: Literal["skill", "role", "company", "terms", "filters", "recent"]


@router.get("/suggestions")
async def suggestions(
    session: Session,
    query: Term = "",
    level: Filter = None,
    location: Filter = None,
) -> list[Suggestion]:
    q = fold_query(query)
    if len(q) < 2:
        return []
    jobs = (
        select(Job.id, Job.title, Job.title_normalized, Job.skills_required, Company.name)
        .join(Company)
        .where(*open_job_filters(level, location), Job.platform.in_(BOARDS))
        .cte()
    )
    skills = select(jobs.c.id, func.unnest(jobs.c.skills_required).label("raw")).subquery()
    # Older batches split strings such as "Automation (Ansible, Python)" at every comma.
    # Recover standalone trailing labels and omit fragments with unmatched parentheses.
    raw = func.trim(skills.c.raw)
    skill = case((func.strpos(raw, "(") == 0, func.rtrim(raw, " )")), else_=raw)
    labels = union_all(
        select(skills.c.id, skill.label("term"), literal(0).label("k")).where(
            skill.bool_op("~")("[[:alnum:]]"),
            func.length(func.replace(skill, "(", "")) == func.length(func.replace(skill, ")", "")),
        ),
        select(jobs.c.id, jobs.c.title_normalized, literal(1)),
        select(jobs.c.id, jobs.c.title, literal(1)),
        select(jobs.c.id, jobs.c.name, literal(2)),
    ).subquery()
    term = func.trim(labels.c.term)
    folded = fold_column(term)
    count = func.count(distinct(labels.c.id))
    position = func.strpos(folded, q)
    rows = (
        await session.execute(
            select(func.min(term), func.min(labels.c.k), count)
            .where(position > 0, func.length(term).between(2, 200))
            .group_by(folded)
            .order_by(
                case((folded == q, 0), (position == 1, 1), else_=2),
                count.desc(),
                func.min(labels.c.k),
                func.length(folded),
                folded,
            )
            .limit(6)
        )
    ).all()
    kinds: tuple[Literal["skill", "role", "company"], ...] = ("skill", "role", "company")
    return [Suggestion(term=term, kind=kinds[kind], jobs=n) for term, kind, n in rows]


def _term_pattern(term: str) -> str:
    words = r"[[:space:]]+".join(re.escape(t) for t in term.split())
    return r"(^|[^[:alnum:]_+#])" + words + r"($|[^[:alnum:]_+#])"


@router.get("/jobs")
async def recommended_jobs(
    session: Session,
    query: Term = "",
    level: Filter = None,
    location: Filter = None,
    limit: Annotated[int, Query(ge=1, le=12)] = 4,
) -> list[Recommendation]:
    q = " ".join(query.lower().split())
    filters = [*open_job_filters(level, location), Job.platform.in_(BOARDS)]
    reason: ColumnElement[str] = literal("filters" if level or location else "recent", type_=String)
    score: ColumnElement[int] = literal(0)
    if q:
        # Match whole technical terms, including literal C++, C# and .NET.
        terms = list(dict.fromkeys(q.split()))
        # Long pasted text uses one phrase to bound the number of SQL predicates.
        if len(terms) > 10:
            terms = [q]
        title = fold_column(func.concat_ws(" ", Job.title, Job.title_normalized))
        skills = fold_column(func.array_to_string(Job.skills_required, " "))
        company = fold_column(Company.name)
        structured = func.concat_ws(" ", title, skills, company)
        for term in terms:
            pattern = _term_pattern(fold_query(term))
            filters.append(
                structured.bool_op("~")(pattern)
                | Job.description_cleaned.bool_op("~*")(_term_pattern(term))
            )
        phrase = _term_pattern(fold_query(q))
        skill_hit = skills.bool_op("~")(phrase)
        role_hit = title.bool_op("~")(phrase)
        company_hit = company.bool_op("~")(phrase)
        score = (
            case((skill_hit, 5), else_=0)
            + case((role_hit, 6), else_=0)
            + case((company_hit, 4), else_=0)
        )
        if len(terms) > 1:
            for term in terms:
                pattern = _term_pattern(fold_query(term))
                score += case((title.bool_op("~")(pattern), 3), else_=0)
                score += case((skills.bool_op("~")(pattern), 2), else_=0)
        reason = case(
            (role_hit, "role"), (skill_hit, "skill"), (company_hit, "company"), else_="terms"
        )

    rows = (
        await session.execute(
            select(Job, reason.label("reason"), score.label("match_score"))
            .join(Company)
            .where(*filters)
            .options(
                contains_eager(Job.company),
                load_only(
                    Job.id,
                    Job.title,
                    Job.title_normalized,
                    Job.platform,
                    Job.source_url,
                    Job.job_level,
                    Job.job_type,
                    Job.location,
                    Job.salary_min,
                    Job.salary_max,
                    Job.salary_currency,
                    Job.salary_negotiable,
                    Job.skills_required,
                    Job.posted_at,
                ),
            )
            .order_by(score.desc(), Job.posted_at.desc().nulls_last(), Job.id.desc())
            .limit(120)
        )
    ).all()
    recommendations: list[Recommendation] = []
    companies: Counter[str] = Counter()
    seen: set[tuple[str, str, tuple[str, ...]]] = set()
    for job, matched_by, _ in rows:
        employer = job.company.name_normalized
        identity = (
            employer,
            " ".join(job.title.casefold().split()),
            tuple(sorted(job.location or [])),
        )
        if identity in seen or companies[employer] >= 2:
            continue
        seen.add(identity)
        companies[employer] += 1
        recommendations.append(
            Recommendation(job=JobSummary.model_validate(job), reason=matched_by)
        )
        if len(recommendations) == limit:
            break
    return recommendations
