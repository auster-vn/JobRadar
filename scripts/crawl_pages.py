"""Read a single source page or resume the unprocessed detail cards on that page."""

import asyncio
import hashlib
import json
import re
from datetime import UTC, datetime
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx
from bs4 import BeautifulSoup

from scrapers.common.http_client import EthicalHttpClient, RobotsDeniedError
from scrapers.common.it_scope import is_it_role
from scrapers.common.validator import RawJobValidator
from scrapers.itviec import scraper as itviec
from scrapers.itviec.parser import parse_listing as parse_itviec
from scrapers.topcv import scraper as topcv
from scrapers.topcv.parser import parse_listing as parse_topcv
from scrapers.vietnamworks import scraper as vietnamworks
from scrapers.vietnamworks.parser import parse_search_response
from scripts.daily_it_ingestion import HOSTS, VN, record, verified_detail

DETAILS_PER_SLICE = 8


class ListingChanged(ValueError):
    pass


class DetailInterrupted(Exception):
    """A source stopped mid-page after the worker processed part of the listing."""

    def __init__(self, checkpoint: dict[str, Any], error: Exception) -> None:
        super().__init__(str(error))
        self.checkpoint = checkpoint
        self.error = error


def html_page(
    source: str, html: str, page: int
) -> tuple[list[RawJobValidator], bool, list[str], int | None]:
    soup = BeautifulSoup(html, "html.parser")
    total_pages: int | None
    if source == "topcv":
        jobs = parse_topcv(html)
        main = soup.select_one(".job-list-search-result") or soup
        ids = [str(n["data-job-id"]) for n in main.select(".job-item-search-result[data-job-id]")]
        pager = soup.select_one("#job-listing-paginate-text")
        count = re.search(
            r"(\d+)\s*/\s*(\d+)\s*trang", pager.get_text(" ", strip=True) if pager else "", re.I
        )
        if not count or int(count[1]) != page:
            raise ListingChanged("missing_or_wrong_page")
        total_pages = int(count[2])
        if total_pages < page:
            raise ListingChanged("unexpected_page_count")
        last = page == total_pages
    else:
        jobs = parse_itviec(html)
        ids = [str(n["data-job-key"]) for n in soup.select("div.job-card[data-job-key]")]
        next_link = soup.select_one("link[rel~=next][href],a[rel~=next][href]")
        if next_link:
            target = urlsplit(str(next_link["href"]))
            if parse_qs(target.query).get("page") != [str(page + 1)]:
                raise ListingChanged("unexpected_next_page")
        last = next_link is None
        total_pages = page if last else None
        if last and not soup.select_one("a[rel~=prev],link[rel~=prev],.pagination,.page-item"):
            raise ListingChanged("unverified_last_page")
    if not jobs:
        raise ListingChanged("no_listing_cards")
    return jobs, last, ids, total_pages


def signature(ids: list[str]) -> str:
    return hashlib.sha256("\n".join(sorted(ids)).encode()).hexdigest()


def listing_signature(job: RawJobValidator) -> str:
    card = job.model_dump(mode="json", exclude={"posted_at", "scraped_at"})
    # Public listings often express posting time as a relative age.
    card["posted_day"] = job.posted_at.astimezone(VN).date().isoformat()
    return hashlib.sha256(json.dumps(card, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


async def collect_slice(
    source: str,
    cursor: dict[str, Any],
    client: EthicalHttpClient,
    *,
    detail_limit: int = DETAILS_PER_SLICE,
    deadline: float | None = None,
) -> dict[str, Any]:
    page = int(cursor.get("page", 1))
    seen = datetime.now(UTC)
    counts = {"examined": 0, "unverified": 0, "ineligible": 0, "unavailable": 0, "duplicates": 0}
    rows: dict[str, dict[str, object]] = {}
    total_pages = cursor.get("total_pages")
    pending = cursor.get("pending")
    last = cursor.get("last", False)
    fingerprint = cursor.get("fingerprint", "")
    html_board = source in ("itviec", "topcv")
    if pending is None:
        async with asyncio.timeout_at(deadline):
            if source == "vietnamworks":
                payload = await client.post_json(
                    vietnamworks.SEARCH_URL,
                    vietnamworks.VietnamWorksScraper._payload(page - 1),
                    policy_url=vietnamworks.LISTING_URL,
                    use_cache=False,
                )
                jobs, total_pages = parse_search_response(payload)
                if payload["meta"].get("page") != page - 1 or (
                    not payload["data"] and page < total_pages
                ):
                    raise ListingChanged("unexpected_search_page")
                ids = [str(j["jobId"]) for j in payload["data"]]
                counts["ineligible"] += len(ids) - len(jobs)
                last = page >= total_pages
            elif html_board:
                if source == "topcv":
                    listing = topcv.listing_url(page)
                else:
                    listing = (
                        itviec.LISTING_URL if page == 1 else f"{itviec.LISTING_URL}?page={page}"
                    )
                jobs, last, ids, total_pages = html_page(
                    source, await client.get(listing, use_cache=False), page
                )
                counts["unverified"] += len(set(ids) - {j.platform_job_id for j in jobs})
            else:
                raise ValueError("Unknown source")
        previous = fingerprint
        fingerprint = signature(ids)
        if page > 1 and fingerprint == previous and ids:
            raise ListingChanged("repeated_listing_page")
        counts["examined"] = len(ids)
        candidates = {
            j.platform_job_id: j
            for j in jobs
            if is_it_role(j.title, category=j.it_category, specialist_board=source == "itviec")
        }
        counts["ineligible"] += len(jobs) - len(candidates)
        confirmed = set(cursor.get("verified_signatures", [])) if html_board else set()
        pending = []
        for candidate in candidates.values():
            if confirmed and listing_signature(candidate) in confirmed:
                counts["duplicates"] += 1
            else:
                pending.append(candidate.model_dump(mode="json"))
    limit = detail_limit if html_board else len(pending)
    interruption: Exception | None = None
    for index, item in enumerate(pending[:limit]):
        job = RawJobValidator.model_validate(item)
        original_card = job
        if html_board:
            url = urlsplit(str(job.source_url))
            if url.scheme != "https" or url.netloc != HOSTS[source]:
                counts["unverified"] += 1
                continue
            try:
                async with asyncio.timeout_at(deadline):
                    html = await client.get(
                        url._replace(query="", fragment="").geturl(), use_cache=False
                    )
            except (httpx.HTTPError, RobotsDeniedError, TimeoutError) as exc:
                if isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code in (
                    404,
                    410,
                ):
                    counts["unavailable"] += 1
                    continue
                if index == 0 and cursor.get("pending") is not None:
                    raise
                interruption = exc
                limit = index
                break
            detail = verified_detail(job, html)
            if detail is None:
                counts["unverified"] += 1
                continue
            job = detail
        row = record(job, seen)
        if row is None:
            counts["ineligible"] += 1
        else:
            if html_board:
                row["listing_signature"] = listing_signature(original_card)
            rows[job.platform_job_id] = row
    remaining = pending[limit:]
    next_cursor: dict[str, Any] = {
        "page": page if remaining or last else page + 1,
        "fingerprint": fingerprint,
    }
    if total_pages is not None:
        next_cursor["total_pages"] = total_pages
    if remaining:
        next_cursor.update(pending=remaining, last=last)
    result = {
        "rows": list(rows.values()),
        "cursor": next_cursor,
        "done": bool(last and not remaining),
        "pages_read": int(not remaining),
        "counts": counts,
    }
    if interruption is not None:
        raise DetailInterrupted(result, interruption) from interruption
    return result
