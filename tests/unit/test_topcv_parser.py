from datetime import UTC, datetime

import pytest

from scrapers.topcv.parser import listing_page_count, parse_listing
from scripts.crawl_pages import html_page

HTML = """
<div class="job-item-search-result" data-job-id="2224804">
  <div class="avatar"><img data-src="https://img.test/company.png"></div>
  <h3 class="title"><a href="https://www.topcv.vn/viec-lam/ml-engineer/2224804.html?tracking=1">
    <span>Machine Learning Engineer Fresher</span></a></h3>
  <span class="company-name">Example Technology</span>
  <label class="salary"><span>12.5 - 19.5 triệu</span></label>
  <label class="address"><span class="city-text">Đà Nẵng (mới)</span></label>
  <label class="exp"><span>Dưới 1 năm</span></label>
  <div class="box-icon"><label class="address">Đăng 1 tuần trước</label></div>
</div>
<span id="job-listing-paginate-text"><span>1</span> / 7 trang</span>
"""


def test_parse_current_topcv_card_contract() -> None:
    now = datetime(2026, 7, 16, 12, tzinfo=UTC)
    jobs = parse_listing(HTML, now=now)

    assert len(jobs) == 1
    job = jobs[0]
    assert job.platform == "topcv"
    assert job.platform_job_id == "2224804"
    assert str(job.source_url) == "https://www.topcv.vn/viec-lam/ml-engineer/2224804.html"
    assert job.title == "Machine Learning Engineer Fresher"
    assert job.company_name == "Example Technology"
    assert job.salary_text == "12.5 - 19.5 triệu"
    assert job.location == ["Đà Nẵng"]
    assert job.experience_years_min == 0
    assert job.experience_years_max == 1
    assert job.posted_at == datetime(2026, 7, 9, 12, tzinfo=UTC)


def test_parse_topcv_page_count() -> None:
    assert listing_page_count(HTML) == 7
    assert listing_page_count("<html></html>") == 1


def test_branded_employer_posting_uses_matching_job_id() -> None:
    html = """<div class="job-list-search-result">
    <div class="job-item-search-result" data-job-id="42">
    <h3 class="title"><a href="/brand/acme/tuyen-dung/business-analyst-j42.html?ref=homepage">
    Business Analyst</a></h3>
    <span class="company-name">ACME</span></div></div>"""
    (job,) = parse_listing(html)
    assert job.it_category and job.title == "Business Analyst"
    assert (
        str(job.source_url)
        == "https://www.topcv.vn/brand/acme/tuyen-dung/business-analyst-j42.html"
    )
    assert not parse_listing(html.replace("analyst-j42", "analyst-j24"))


def test_queue_keeps_the_source_page_count() -> None:
    _, last, _, total = html_page("topcv", HTML, 1)
    assert total == 7 and not last
    _, last, _, total = html_page("topcv", HTML.replace("/ 7 trang", "/ 1 trang"), 1)
    assert total == 1 and last


@pytest.mark.asyncio
async def test_collector_skips_only_current_verified_listing_cards() -> None:
    import json
    from datetime import timedelta
    from typing import cast

    from scrapers.common.http_client import EthicalHttpClient
    from scripts.crawl_pages import collect_slice

    class Source:
        listing = HTML
        detail_requests = 0

        async def get(self, url: str, *, use_cache: bool = True) -> str:
            if "tim-viec-lam" in url:
                return self.listing
            self.detail_requests += 1
            today = datetime.now(UTC).date()
            detail = {
                "@type": "JobPosting",
                "hiringOrganization": {"name": "Example Technology"},
                "title": "Machine Learning Engineer Fresher",
                "datePosted": (today - timedelta(days=2)).isoformat(),
                "validThrough": (today + timedelta(days=14)).isoformat(),
            }
            return '<script type="application/ld+json">' + json.dumps(detail) + "</script>"

    source = Source()
    client = cast(EthicalHttpClient, source)
    first = await collect_slice("topcv", {"page": 1}, client)
    verified = first["rows"][0]["listing_signature"]
    repeated = await collect_slice("topcv", {"page": 1, "verified_signatures": [verified]}, client)
    assert source.detail_requests == 1 and repeated["counts"]["duplicates"] == 1
    assert repeated["rows"] == [] and repeated["pages_read"] == 1
    source.listing = HTML.replace("12.5 - 19.5", "15 - 22")
    changed = await collect_slice("topcv", {"page": 1, "verified_signatures": [verified]}, client)
    assert source.detail_requests == 2 and changed["rows"][0]["listing_signature"] != verified
    await collect_slice("topcv", {"page": 1}, client)
    assert source.detail_requests == 3


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [429, 403])
async def test_interrupted_detail_preserves_page_and_resumes_at_failed_card(status: int) -> None:
    import json
    from datetime import timedelta
    from typing import cast

    import httpx

    from scrapers.common.http_client import EthicalHttpClient
    from scripts.crawl_worker import collect_outcome

    requests = []

    class Source:
        async def get(self, url, *, use_cache=True):
            if "tim-viec-lam" in url:
                requests.append("listing")
                return HTML + HTML.replace("2224804", "2224805")
            job_id = url.rsplit("/", 1)[1].split(".")[0]
            requests.append(job_id)
            if job_id == "2224805" and requests.count(job_id) == 1:
                response = httpx.Response(
                    status, request=httpx.Request("GET", url), headers={"Retry-After": "1200"}
                )
                response.raise_for_status()
            today = datetime.now(UTC).date()
            node = {
                "@type": "JobPosting",
                "title": "Machine Learning Engineer Fresher",
                "hiringOrganization": {"name": "Example Technology"},
                "datePosted": (today - timedelta(days=2)).isoformat(),
                "validThrough": (today + timedelta(days=14)).isoformat(),
            }
            return '<script type="application/ld+json">' + json.dumps(node) + "</script>"

    client = cast(EthicalHttpClient, Source())
    first, failure = await collect_outcome({"source": "topcv", "cursor_state": {"page": 1}}, client)
    assert failure == (("retry", "http_429", 1200) if status == 429 else ("blocked", "http_403", 0))
    assert first is not None and not first["done"] and first["pages_read"] == 0
    assert first["counts"]["examined"] == 2
    assert [r["platform_job_id"] for r in first["rows"]] == ["2224804"]
    assert [r["platform_job_id"] for r in first["cursor"]["pending"]] == ["2224805"]
    if status == 429:
        resumed, failure = await collect_outcome(
            {"source": "topcv", "cursor_state": first["cursor"]}, client
        )
        assert failure is None and resumed is not None and resumed["pages_read"] == 1
        assert resumed["cursor"]["page"] == 2 and resumed["counts"]["examined"] == 0
        assert [r["platform_job_id"] for r in resumed["rows"]] == ["2224805"]
        assert requests == ["listing", "2224804", "2224805", "2224805"]
