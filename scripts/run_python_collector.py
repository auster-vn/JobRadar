"""Drain the two public HTML boards from the existing JobRadar collector using daily leases."""

import argparse
import asyncio
import json
import logging
import re
from pathlib import Path
from typing import Any

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from api.core.config import get_settings
from scrapers.common.http_client import EthicalHttpClient
from scripts.crawl_pages import DETAILS_PER_SLICE
from scripts.crawl_worker import PYTHON_BOARDS, collect_outcome

API = "https://jobradar-api-free.onrender.com"
LOG = logging.getLogger(__name__)


class TemporaryWorkerError(Exception):
    pass


@retry(
    retry=retry_if_exception_type((httpx.TransportError, TemporaryWorkerError)),
    stop=stop_after_attempt(5),
    wait=wait_exponential(min=2, max=30),
    reraise=True,
)
async def post(
    api: httpx.AsyncClient, path: str, body: dict[str, Any] | None = None
) -> dict[str, Any]:
    response = await api.post(path, json=body)
    if response.status_code == 409:
        return {"status": "lease_replaced"}
    if response.status_code >= 500:
        raise TemporaryWorkerError("Worker service temporarily unavailable")
    response.raise_for_status()
    data: dict[str, Any] = response.json()
    return data


async def run(api: httpx.AsyncClient, source: str, slices: int | None) -> str:
    path = f"/api/crawl/worker/{source}"
    count = 0
    interval = 10 if source == "topcv" else 5
    async with EthicalHttpClient(
        get_settings().scraper_user_agent, minimum_interval_seconds=interval, cache_ttl_seconds=180
    ) as client:
        while slices is None or count < slices:
            state = await post(api, path + "/claim")
            if "claim" not in state:
                status = str(state["status"])
                if status not in ("retry", "running", "queued") or slices is not None:
                    return status
                await asyncio.sleep(max(5, min(900, int(state.get("wait_seconds") or 5))))
                continue
            claim = state["claim"]
            saved_interval = int(claim["cursor_state"].get("min_interval", 0))
            if saved_interval > interval:
                interval = min(30, saved_interval)
                client.increase_minimum_interval(interval)
            # Leave time for the listing, robots policy and commit within the four-minute lease.
            detail_limit = min(DETAILS_PER_SLICE, 80 // interval)
            result, failure = await collect_outcome(
                claim, client, detail_limit=detail_limit, timeout_seconds=170
            )
            if failure and failure[1] == "http_429":
                interval = min(30, interval * 2)
                client.increase_minimum_interval(interval)
            # During a rolling release, older APIs accept only a failure for this lease.
            if failure and not state.get("supports_interrupted_slice"):
                result = None
            receipt = await post(
                api,
                path + "/finish",
                {"attempt": claim["attempt"], "result": result, "failure": failure},
            )
            count += 1
            LOG.info("%s page %d %s", source, claim["cursor_state"]["page"], receipt["status"])
    return "slice_limit"


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--token-file", required=True, type=Path)
    parser.add_argument("--source", choices=PYTHON_BOARDS, help="Resume only this board")
    parser.add_argument("--slices", type=int, help="Bound each board for a smoke run")
    args = parser.parse_args()
    if args.slices is not None and args.slices < 1:
        parser.error("--slices must be positive")
    if args.token_file.stat().st_mode & 0o077:
        parser.error("Collector ticket file must be private (chmod 600)")
    key = args.token_file.read_text().strip()
    if not re.fullmatch("[0-9a-f]{64}", key):
        parser.error("Invalid ticket")
    boards = (args.source,) if args.source else PYTHON_BOARDS
    async with httpx.AsyncClient(
        base_url=API, follow_redirects=False, timeout=100, headers={"X-JobRadar-Collector-Key": key}
    ) as api:
        results = await asyncio.gather(
            *(run(api, source, args.slices) for source in boards), return_exceptions=True
        )
    states = {
        s: r if isinstance(r, str) else type(r).__name__
        for s, r in zip(boards, results, strict=True)
    }
    print(json.dumps(states))
    return int(
        any(state not in ("completed", "partial", "slice_limit") for state in states.values())
    )


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)
    LOG.setLevel(logging.INFO)
    raise SystemExit(asyncio.run(main()))
