"""Collect one bounded daily batch per board and render replayable PostgreSQL transactions."""

import argparse
import asyncio
import base64
import json
import logging
import re
import uuid
from datetime import UTC, date, datetime, time
from itertools import chain
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import httpx
from bs4 import BeautifulSoup

from api.core.config import get_settings
from nlp.location_normalizer import normalize_locations
from nlp.salary_parser import parse_salary
from nlp.title_normalizer import LEVEL_PATTERNS, normalize_title
from scrapers.common.http_client import EthicalHttpClient
from scrapers.common.it_scope import is_it_role
from scrapers.common.validator import RawJobValidator
from scrapers.itviec.scraper import ITViecScraper
from scrapers.topcv.scraper import TopCVScraper
from scrapers.vietnamworks.scraper import VietnamWorksScraper
from workers.scrape_tasks import _normalize_company

SOURCES = ("itviec", "topcv", "vietnamworks")
HOSTS = {
    "itviec": "itviec.com",
    "topcv": "www.topcv.vn",
    "vietnamworks": "www.vietnamworks.com",
}
VN = ZoneInfo("Asia/Ho_Chi_Minh")
LOG = logging.getLogger(__name__)


def instant(value: str, end: bool = False) -> datetime:
    if len(value) == 10:
        return datetime.combine(date.fromisoformat(value), time.max if end else time.min, VN)
    parsed = datetime.fromisoformat(value)
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=VN)


def identity(value: str) -> str:
    return re.sub(r"[^\w]+", "", value.casefold())


def verified_detail(job: RawJobValidator, html: str) -> RawJobValidator | None:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup.select('script[type="application/ld+json"]'):
        try:
            obj = json.loads(tag.get_text())
        except ValueError:
            continue
        candidates = obj if isinstance(obj, list) else [obj]
        graph = chain.from_iterable(
            item["@graph"]
            for item in candidates
            if isinstance(item, dict) and isinstance(item.get("@graph"), list)
        )
        for node in chain(candidates, graph):
            if not isinstance(node, dict):
                continue
            kind = node.get("@type")
            if kind != "JobPosting" and not (isinstance(kind, list) and "JobPosting" in kind):
                continue
            org = node.get("hiringOrganization") or {}
            if not isinstance(org, dict) or identity(str(org.get("name", ""))) != identity(
                job.company_name
            ):
                continue
            title = soup.find("h1")
            if identity(job.title) not in {
                identity(str(node.get("title", ""))),
                identity(title.get_text(" ", strip=True) if title else ""),
            }:
                continue
            posted, expiry = node.get("datePosted"), node.get("validThrough")
            if not isinstance(posted, str) or not isinstance(expiry, str):
                continue
            try:
                posted_at, expires_at = instant(posted), instant(expiry, end=True)
            except ValueError:
                continue
            tags = node.get("skills")
            if isinstance(tags, str):
                tags = tags.split(",")
            skills = job.skills + (
                [s for s in tags if isinstance(s, str)] if isinstance(tags, list) else []
            )
            employment = {
                "FULL_TIME": "full_time",
                "PART_TIME": "part_time",
                "INTERN": "internship",
            }
            places = node.get("jobLocation", [])
            if not isinstance(places, list):
                places = [places]
            addresses = [
                p["address"]
                for p in places
                if isinstance(p, dict) and isinstance(p.get("address"), dict)
            ]
            cities = [a.get("addressRegion") or a.get("addressLocality") for a in addresses]
            return job.model_copy(
                update={
                    "location": job.location or [c for c in cities if isinstance(c, str) and c],
                    "posted_at": posted_at,
                    "expires_at": expires_at,
                    "skills": list(
                        dict.fromkeys(s.strip() for s in skills if 0 < len(s.strip()) <= 90)
                    ),
                    "job_type": employment.get(str(node.get("employmentType"))),
                }
            )
    return None


def record(job: RawJobValidator, seen: datetime) -> dict[str, object] | None:
    url = urlsplit(str(job.source_url))
    if url.scheme != "https" or url.netloc != HOSTS[job.platform]:
        return None
    if not job.expires_at or not (job.posted_at <= seen < job.expires_at):
        return None
    if not is_it_role(
        job.title, category=job.it_category, specialist_board=job.platform == "itviec"
    ):
        return None
    company = _normalize_company(job.company_name)
    locations = normalize_locations(job.location)
    if not company or not locations:
        return None
    salary_text = job.salary_text
    if salary_text and "sign in" in salary_text.lower():
        salary_text = None
    salary = parse_salary(salary_text)
    levels = [level for pattern, level in LEVEL_PATTERNS if re.search(pattern, job.title, re.I)]
    level = job.job_level or (levels[0] if len(levels) == 1 else None)
    if not level and not levels and re.search(r"\b(?:middle|mid)\b", job.title, re.I):
        level = "mid"
    return {
        "platform_job_id": job.platform_job_id,
        "source_url": url._replace(query="", fragment="").geturl(),
        "title": job.title,
        "title_normalized": normalize_title(job.title).title,
        "job_level": level,
        "company_name": job.company_name,
        "company_key": company,
        "location": locations,
        "skills": job.skills,
        "job_type": job.job_type,
        "posted_at": job.posted_at.isoformat(),
        "expires_at": job.expires_at.isoformat(),
        "salary_text": salary_text,
        "salary_min": salary.min_vnd,
        "salary_max": salary.max_vnd,
        "salary_negotiable": bool(
            salary_text and re.search(r"thoả thuận|thỏa thuận|negotiab", salary_text, re.I)
        ),
        "experience_years_min": job.experience_years_min,
        "experience_years_max": job.experience_years_max,
    }


def batch_sql(source: str, batch_id: uuid.UUID, payload: str, *, claimed: bool) -> str:
    if source not in SOURCES:
        raise ValueError("Unknown source")
    hosted = Path(__file__).with_name("hosted")
    sql = (hosted / "apply_job_batch.sql").read_text().replace("ENCODED_JOB_BATCH", payload)
    if not claimed:
        return sql
    wrapper = (hosted / "apply_claimed_batch.sql").read_text()
    return (
        wrapper.replace("CLAIM_UUID", str(batch_id))
        .replace("CLAIM_SOURCE", source)
        .replace(
            "BATCH_TRANSACTION_BODY", sql.strip().removeprefix("BEGIN;").removesuffix("COMMIT;")
        )
    )


async def collect(
    source: str, out: Path, pages: int, details: int, claim: uuid.UUID | None = None
) -> bool:
    started = datetime.now(UTC)
    rows: dict[str, dict[str, object]] = {}
    errors = 0
    counts = dict.fromkeys(
        ("candidates", "unverified", "ineligible", "duplicate", "unavailable"), 0
    )
    try:
        async with EthicalHttpClient(get_settings().scraper_user_agent) as client:
            if source == "vietnamworks":
                jobs = await VietnamWorksScraper(client).scrape(pages)
            elif source == "topcv":
                jobs = await TopCVScraper(client).scrape(pages)
            else:
                jobs = await ITViecScraper(client).scrape(pages)
            remaining = details
            for job in jobs:
                if source != "vietnamworks":
                    if not is_it_role(
                        job.title, category=job.it_category, specialist_board=source == "itviec"
                    ):
                        continue
                    url = urlsplit(str(job.source_url))
                    if url.scheme != "https" or url.netloc != HOSTS[source]:
                        continue
                    if remaining == 0:
                        break
                    remaining -= 1
                    counts["candidates"] += 1
                    try:
                        html = await client.get(url._replace(query="", fragment="").geturl())
                        detail = verified_detail(job, html)
                    except httpx.HTTPStatusError as exc:
                        if exc.response.status_code in (404, 410):
                            counts["unavailable"] += 1
                            continue
                        raise
                    except (ValueError, TypeError):
                        errors += 1
                        continue
                    if detail is None:
                        counts["unverified"] += 1
                        continue
                    job = detail
                else:
                    counts["candidates"] += 1
                data = record(job, datetime.now(UTC))
                if data is not None:
                    counts["duplicate"] += int(job.platform_job_id in rows)
                    rows[job.platform_job_id] = data
                else:
                    counts["ineligible"] += 1
    except Exception as exc:
        LOG.error("%s collection failed (%s)", source, type(exc).__name__)
        errors += 1
    if not rows and not errors:
        LOG.warning("%s returned no verifiable openings", source)
        errors = 1
    batch_id = claim or uuid.uuid4()
    batch = {
        "id": str(batch_id),
        "source": source,
        "started": started.isoformat(),
        "errors": errors,
        "counts": counts,
        "normalizer": "pilot-v1",
        "rows": list(rows.values()),
    }
    # Only base64 reaches the SQL literal, including when source text contains quotes.
    payload = base64.b64encode(json.dumps(batch, ensure_ascii=False).encode()).decode()
    (out / f"{source}.sql").write_text(
        batch_sql(source, batch_id, payload, claimed=claim is not None)
    )
    LOG.info("%s batch=%s eligible=%d errors=%d", source, batch["id"], len(rows), errors)
    return not errors


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path, help="New directory for this run")
    parser.add_argument("--pages", type=int, choices=range(1, 11), default=3)
    parser.add_argument("--details", type=int, choices=range(1, 101), default=40)
    parser.add_argument("--claims", type=Path, help="JSON array returned by claim_cron_sources.sql")
    args = parser.parse_args()
    selected: dict[str, uuid.UUID | None] = dict.fromkeys(SOURCES)
    if args.claims:
        claims = json.loads(args.claims.read_text())
        if not isinstance(claims, list):
            parser.error("--claims must contain an array")
        selected = {}
        for item in claims:
            source = item["source"]
            if source not in SOURCES or source in selected:
                parser.error("Invalid or repeated source in claims")
            selected[source] = uuid.UUID(item["attempt"])
    args.out.mkdir(parents=True, exist_ok=False)
    results = await asyncio.gather(
        *(collect(s, args.out, args.pages, args.details, claim) for s, claim in selected.items())
    )
    return 0 if all(results) else 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    raise SystemExit(asyncio.run(main()))
