"""Exercise PostgreSQL ranking and scope against labeled, transaction-local listings."""

import uuid
from collections import Counter
from datetime import UTC, datetime, timedelta
from math import log2

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from api.core.config import get_settings
from api.models import Company, Job
from api.routers.discovery import recommended_jobs, suggestions
from api.routers.jobs import list_jobs

# (query, strongest fixture); a newer posting mentions every term only in prose.
JUDGMENTS = [
    ("Python", "Python Engineer"),
    ("Java", "Java Developer"),
    ("C++", "Embedded C++"),
    ("C#", "C# Developer"),
    (".NET", ".NET Engineer"),
    ("DevOps", "DevOps Engineer"),
    ("React", "React Developer"),
    ("PostgreSQL", "PostgreSQL DBA"),
    ("Dữ liệu", "Kỹ sư dữ liệu"),
    ("Data Engineer", "Data Engineer"),
]


@pytest.mark.integration
@pytest.mark.asyncio(loop_scope="module")
async def test_discovery_on_labeled_catalogue() -> None:
    now = datetime.now(UTC)
    location = f"test-{uuid.uuid4()}"
    # asyncpg connections belong to the event loop that opened them.
    engine = create_async_engine(get_settings().database_url, poolclass=NullPool)
    async with AsyncSession(engine) as session:
        employers = [
            Company(name=f"Đại Việt {i}", name_normalized=str(uuid.uuid4())) for i in range(3)
        ]
        session.add_all(employers)
        await session.flush()

        def add(title: str, skills: list[str], i: int = 0, **changes: object) -> Job:
            fields = dict(
                platform="itviec",
                platform_job_id=str(uuid.uuid4()),
                company_id=employers[i].id,
                title=title,
                title_normalized=title,
                skills_required=skills,
                location=[location],
                job_level="mid",
                posted_at=now,
            )
            job = Job(**(fields | changes))
            session.add(job)
            return job

        for i, (q, title) in enumerate(JUDGMENTS):
            add(title, [q], i % 3, posted_at=now - timedelta(days=i + 1))
        broad = add("IT Consultant", [], description_cleaned=", ".join(q for q, _ in JUDGMENTS))
        add("JavaScript Engineer", ["JavaScript"])
        add("Embedded C++", ["C++"], 2, platform="topcv", posted_at=now - timedelta(days=5))
        add("Chuyên viên nền tảng", [], title_normalized="Platform Engineer")
        add("Hidden closed", ["ZzHidden"], is_active=False)
        add("Hidden demo", ["ZzHidden"], platform="demo")
        add("Hidden platform", ["ZzHidden"], platform="linkedin")
        add("Hidden future", ["ZzHidden"], posted_at=now + timedelta(days=1))
        add("Hidden expired", ["ZzHidden"], expires_at=now - timedelta(days=1))
        add("Other city", ["ZzHidden"], location=["Other"])
        add("Other level", ["ZzHidden"], job_level="senior")
        await session.flush()
        scope = dict(location=location, level="mid")

        assert await suggestions(session, query="z", **scope) == []
        assert await suggestions(session, query="ZzHidden", **scope) == []
        assert await recommended_jobs(session, query="ZzHidden", **scope) == []
        assert (await suggestions(session, query="du lieu", **scope))[0].term == "Dữ liệu"
        assert (await suggestions(session, query="dai viet", **scope))[0].kind == "company"
        assert (await recommended_jobs(session, query="du lieu", **scope))[
            0
        ].job.title == "Kỹ sư dữ liệu"
        assert (await list_jobs(session, query="du lieu", **scope)).data
        roles = await suggestions(session, query="Platform Engineer", **scope)
        assert roles[0].kind == "role" and roles[0].jobs == 1
        assert (await list_jobs(session, query=roles[0].term, **scope)).data
        assert (await list_jobs(session, query="%_", **scope)).data == []
        cpp = await suggestions(session, query="C++", **scope)
        assert cpp[0].term == "C++" and cpp[0].jobs == 2
        recommendations = await recommended_jobs(session, query="C++", **scope)
        assert sum(r.job.title == "Embedded C++" for r in recommendations) == 1
        assert (await recommended_jobs(session, query="C", **scope)) == []
        assert all(
            r.job.title != "JavaScript Engineer"
            for r in await recommended_jobs(session, query="Java", **scope)
        )
        cold = await recommended_jobs(session, location=location, limit=12)
        assert cold and max(Counter(r.job.company.id for r in cold).values()) <= 2
        assert all(r.reason == "filters" for r in cold)
        assert all(r.reason == "recent" for r in await recommended_jobs(session, limit=2))

        def ndcg(grades: list[int]) -> float:
            return sum((2**grade - 1) / log2(rank + 2) for rank, grade in enumerate(grades[:3]))

        ranked_scores, baseline_scores = [], []
        for query, best in JUDGMENTS:
            ranked = await recommended_jobs(session, query=query, **scope)
            assert ranked[0].job.title == best
            assert ranked[0].reason == "role"
            assert any(r.job.id == broad.id and r.reason == "terms" for r in ranked)
            baseline = sorted(ranked, key=lambda r: r.job.posted_at or now, reverse=True)
            grades = [3 if r.job.title == best else 1 for r in ranked]
            ideal = ndcg(sorted(grades, reverse=True))
            ranked_scores.append(ndcg(grades) / ideal)
            baseline_scores.append(
                ndcg([3 if r.job.title == best else 1 for r in baseline]) / ideal
            )
        assert sum(ranked_scores) / len(JUDGMENTS) == 1.0
        assert sum(baseline_scores) < sum(ranked_scores)
        print(
            f"nDCG@3 on {len(JUDGMENTS)} fixed queries: "
            f"ranked {sum(ranked_scores) / len(JUDGMENTS):.3f}, "
            f"recency {sum(baseline_scores) / len(JUDGMENTS):.3f}"
        )

        add("Network Administrator", ["Network Automation (ansible", "Python)", "Python", "...)"])
        add("Network Operator", ["Python)", "Routing (BGP, OSPF)"])
        await session.flush()
        python_skills = await suggestions(session, query="pyt", **scope)
        assert (python_skills[0].term, python_skills[0].jobs) == ("Python", 3)
        assert all(item.term != "Python)" for item in python_skills)
        assert await suggestions(session, query="Network Automation", **scope) == []
        assert await suggestions(session, query="...", **scope) == []
        assert (await suggestions(session, query="Routing", **scope))[
            0
        ].term == "Routing (BGP, OSPF)"
        await session.rollback()
