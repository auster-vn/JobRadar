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
    assert is_it_role("Incident Commander", specialist_board=True)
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
        async def get(self, url: str, *, use_cache: bool = True) -> str:
            return "<html>missing structured posting</html>"

    client = cast(EthicalHttpClient, Client())
    first = asyncio.run(
        collect_slice("topcv", {"page": 3, "total_pages": 3, "last": True, "pending": jobs}, client)
    )
    assert not first["done"] and first["pages_read"] == 0 and len(first["cursor"]["pending"]) == 2
    second = asyncio.run(collect_slice("topcv", first["cursor"], client))
    assert first["cursor"]["total_pages"] == second["cursor"]["total_pages"] == 3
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


def test_collector_requires_worker_ticket_and_rejects_other_board() -> None:
    from fastapi.testclient import TestClient

    from api.main import app

    with TestClient(app) as api:
        assert api.post("/api/crawl/worker/itviec/claim").status_code == 401
        assert (
            api.post(
                "/api/crawl/worker/vietnamworks/claim",
                headers={"X-JobRadar-Collector-Key": "1" * 64},
            ).status_code
            == 401
        )


def test_receipt_rejects_foreign_urls_before_database(monkeypatch: pytest.MonkeyPatch) -> None:
    from fastapi.testclient import TestClient

    from api.main import app
    from api.routers import crawl

    async def authenticated(source: str, key: str) -> None:
        pass

    monkeypatch.setattr(crawl, "authenticate_collector", authenticated)
    body = {
        "attempt": "84947bf8-8b97-4060-aa6d-c3b5ed819f9e",
        "result": {
            "rows": [{"source_url": "https://example.org/job", "platform_job_id": "1"}],
            "cursor": {"page": 2},
            "done": False,
            "pages_read": 1,
            "counts": {"examined": 1, "unavailable": 0, "ineligible": 0, "unverified": 0},
        },
    }
    with TestClient(app) as api:
        assert api.post("/api/crawl/worker/topcv/finish", json=body).status_code == 422


@pytest.mark.asyncio
async def test_topcv_rate_limit_slows_same_client_and_shrinks_detail_batch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from typing import Any

    import httpx

    from scrapers.common.http_client import EthicalHttpClient
    from scripts import run_python_collector as worker

    limits: list[int] = []
    delays: list[float] = []
    receipts: list[dict[str, Any]] = []

    async def collect(
        claim: dict[str, Any], client: EthicalHttpClient, *, detail_limit: int, timeout_seconds: int
    ) -> tuple[None, tuple[str, str, int]]:
        assert timeout_seconds < 240
        limits.append(detail_limit)
        return None, ("retry", "http_429", 1200)

    async def api_post(
        api: httpx.AsyncClient, path: str, body: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        if path.endswith("/finish"):
            assert body is not None
            receipts.append(body)
            return {"status": "committed"}
        return {"claim": {"source": "topcv", "attempt": "test", "cursor_state": {"page": 1}}}

    original = EthicalHttpClient.increase_minimum_interval

    def slow(client: EthicalHttpClient, seconds: float) -> None:
        delays.append(seconds)
        original(client, seconds)

    monkeypatch.setattr(worker, "post", api_post)
    monkeypatch.setattr(worker, "collect_outcome", collect)
    monkeypatch.setattr(EthicalHttpClient, "increase_minimum_interval", slow)
    async with httpx.AsyncClient() as api:
        assert await worker.run(api, "topcv", 3) == "slice_limit"
    assert limits == [8, 4, 2] and delays == [20, 30, 30]
    assert all(r["failure"] == ("retry", "http_429", 1200) for r in receipts)


@pytest.mark.asyncio
async def test_runner_can_resume_only_topcv(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    import sys

    from scripts import run_python_collector as worker

    ticket = tmp_path / "ticket"
    ticket.write_text("a" * 64)
    ticket.chmod(0o600)
    boards = []

    async def collect(api, source, slices):
        boards.append(source)
        return "completed"

    monkeypatch.setattr(worker, "run", collect)
    monkeypatch.setattr(
        sys, "argv", ["collector", "--token-file", str(ticket), "--source", "topcv"]
    )
    assert await worker.main() == 0
    assert boards == ["topcv"]


@pytest.mark.asyncio
async def test_restarted_collector_uses_the_saved_interval(monkeypatch: pytest.MonkeyPatch) -> None:
    import httpx

    from scripts import run_python_collector as worker

    async def post(api, path, body=None):
        if path.endswith("/finish"):
            return {"status": "committed"}
        return {"claim": {"attempt": "fixture", "cursor_state": {"page": 7, "min_interval": 20}}}

    async def collect(claim, client, *, detail_limit, timeout_seconds):
        assert detail_limit == 4
        return None, ("retry", "http_429", 900)

    monkeypatch.setattr(worker, "post", post)
    monkeypatch.setattr(worker, "collect_outcome", collect)
    async with httpx.AsyncClient() as api:
        assert await worker.run(api, "topcv", 1) == "slice_limit"


@pytest.mark.asyncio
@pytest.mark.parametrize("supports_checkpoint", [False, True])
async def test_collector_sends_partial_receipts_to_compatible_api(
    monkeypatch: pytest.MonkeyPatch, supports_checkpoint: bool
) -> None:
    import httpx

    from scripts import run_python_collector as worker

    progress = {"cursor": {"pending": [{"platform_job_id": "43"}], "page": 1}}
    failure = ("retry", "http_429", 1200)

    async def collect(*args, **kwargs):
        return progress, failure

    async def post(api, path, body=None):
        if path.endswith("/finish"):
            assert body["failure"] == failure
            assert body["result"] == (progress if supports_checkpoint else None)
            return {"status": "committed"}
        state = {"claim": {"attempt": "fixture", "cursor_state": {"page": 1}}}
        if supports_checkpoint:
            state["supports_interrupted_slice"] = True
        return state

    monkeypatch.setattr(worker, "post", post)
    monkeypatch.setattr(worker, "collect_outcome", collect)
    async with httpx.AsyncClient() as api:
        assert await worker.run(api, "topcv", 1) == "slice_limit"
