import json
from datetime import UTC, datetime

from scrapers.common.skills import parse_posting_skills
from scrapers.common.validator import RawJobValidator
from scripts.daily_it_ingestion import record, verified_detail

NOW = datetime(2026, 1, 2, tzinfo=UTC)


def test_only_balanced_groups_protect_commas_in_skill_strings() -> None:
    assert parse_posting_skills("Unclosed (, Routing (IP (v4, v6), BGP), C++, C#, .NET") == [
        "Unclosed (",
        "Routing (IP (v4, v6), BGP)",
        "C++",
        "C#",
        ".NET",
    ]


def posting() -> RawJobValidator:
    return RawJobValidator(
        platform="topcv",
        platform_job_id="123",
        title="Senior Java Developer",
        company_name="Nhà Tuyển Dụng",
        location=["Hà Nội"],
        source_url="https://www.topcv.vn/viec-lam/dev/123.html?utm=campaign",
        salary_text="20 - 35 triệu",
        posted_at=NOW,
    )


def test_accept_verified_dates_and_ignore_tracking_parameters() -> None:
    job = posting()
    html = (
        '<script type="application/ld+json">'
        + json.dumps(
            {
                "@type": "JobPosting",
                "title": job.title,
                "hiringOrganization": {"name": job.company_name},
                "datePosted": "2026-01-01",
                "validThrough": "2026-01-02",
                "skills": "Java, Network Automation (Ansible, Python), SQL, Java",
            }
        )
        + "</script>"
    )
    detail = verified_detail(job, html)
    assert detail is not None
    row = record(detail, NOW)
    assert row is not None
    assert row["location"] == ["Ha Noi"]
    assert row["skills"] == ["Java", "Network Automation (Ansible, Python)", "SQL"]
    assert row["salary_max"] == 35_000_000
    assert row["source_url"] == "https://www.topcv.vn/viec-lam/dev/123.html"
    assert verified_detail(job, html.replace("2026-01-02", "unknown")) is None
    assert record(detail, datetime(2026, 1, 2, 18, tzinfo=UTC)) is None
    assert verified_detail(job, html.replace("Senior Java Developer", "Other Role")) is None


def test_missing_deadline_or_non_it_role_is_skipped() -> None:
    job = posting()
    assert record(job, NOW) is None
    unrelated = job.model_copy(
        update={"title": "Retail Sales Executive", "expires_at": datetime(2026, 1, 3, tzinfo=UTC)}
    )
    assert record(unrelated, NOW) is None


def test_json_ld_graph_and_list_fields() -> None:
    job = posting()
    html = (
        '<script type="application/ld+json">'
        + json.dumps(
            {
                "@graph": [
                    {
                        "@type": ["Thing", "JobPosting"],
                        "title": job.title,
                        "hiringOrganization": {"name": job.company_name},
                        "datePosted": "2026-01-01",
                        "validThrough": "2026-01-31",
                        "skills": ["Java", "SQL", None],
                    }
                ]
            }
        )
        + "</script>"
    )
    detail = verified_detail(job, html)
    assert detail is not None and detail.skills == ["Java", "SQL"]
