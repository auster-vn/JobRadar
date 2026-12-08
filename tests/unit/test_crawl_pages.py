from datetime import UTC, datetime

import pytest

from scrapers.common.it_scope import is_it_role
from scripts.crawl_pages import ListingChanged, html_page
from scripts.crawl_worker import error_state


@pytest.mark.parametrize(
    "title",
    [
        "Kỹ sư phần cứng",
        "IT Sales Executive",
        "SAP Consultant",
        "Chuyên viên an toàn thông tin",
        "Kỹ thuật viên tin học",
        "Site Reliability Engineer (SRE)",
        "UX Researcher",
        "Kỹ sư dữ liệu",
        "Network Administrator",
        "Software QA",
        "Lập trình nhúng",
    ],
)
def test_it_families(title: str) -> None:
    assert is_it_role(title)


def test_category_disambiguates_roles() -> None:
    assert is_it_role("Delivery Manager", category=True)
    assert not is_it_role("Sales Executive")
    assert not is_it_role("Production QA")
    assert not is_it_role("Civil Engineer", specialist_board=True)


def test_missing_cards_cannot_close_a_scan() -> None:
    for source in ("itviec", "topcv"):
        with pytest.raises(ListingChanged):
            html_page(source, "<html>maintenance</html>", 1)


def test_cursor_survives_a_partial_page() -> None:
    import asyncio
    from typing import cast

    from scrapers.common.http_client import EthicalHttpClient
    from scripts.crawl_pages import collect_slice

    jobs = [
        {
            "platform": "topcv",
            "platform_job_id": str(i),
            "source_url": f"https://www.topcv.vn/viec-lam/dev/{i}.html",
            "title": "Cloud Engineer",
            "company_name": "ACME",
            "posted_at": datetime.now(UTC).isoformat(),
        }
        for i in range(10)
    ]

    class Client:
        async def get(self, url: str) -> str:
            return "<html>missing structured posting</html>"

    client = cast(EthicalHttpClient, Client())
    first = asyncio.run(collect_slice("topcv", {"page": 3, "last": True, "pending": jobs}, client))
    assert not first["done"] and first["pages_read"] == 0 and len(first["cursor"]["pending"]) == 2
    second = asyncio.run(collect_slice("topcv", first["cursor"], client))
    assert second["done"] and second["pages_read"] == 1 and second["counts"]["unverified"] == 2


def test_source_refusal_stops_worker_and_rate_limit_waits() -> None:
    import httpx

    def error(status: int) -> httpx.HTTPStatusError:
        request = httpx.Request("GET", "https://example.org")
        return httpx.HTTPStatusError(
            "status",
            request=request,
            response=httpx.Response(status, headers={"retry-after": "3600"}),
        )

    assert error_state(error(403))[:2] == ("blocked", "http_403")
    assert error_state(error(429)) == ("retry", "http_429", 3600)
