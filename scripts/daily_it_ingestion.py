"""Collect one bounded daily batch per board and render replayable PostgreSQL transactions."""

import argparse
import asyncio
import base64
import json
import logging
import re
import uuid
from datetime import UTC, date, datetime, time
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
from scrapers.common.validator import RawJobValidator
from scrapers.itviec.scraper import ITViecScraper
from scrapers.topcv.scraper import TopCVScraper
from scrapers.vietnamworks.scraper import VietnamWorksScraper
from workers.scrape_tasks import _normalize_company

SOURCES = ("itviec", "topcv", "vietnamworks")
HOSTS = {"itviec": "itviec.com", "topcv": "www.topcv.vn", "vietnamworks": "www.vietnamworks.com"}
VN = ZoneInfo("Asia/Ho_Chi_Minh")
TECH = re.compile(
    r"developer|engineer|architect|analyst|devops|tester|phần mềm|phân tích nghiệp vụ|"
    r"lập trình|an ninh|bảo mật|an toàn thông tin|công nghệ thông tin|kiểm thử|dữ liệu|"
    r"quản trị (mạng|hệ thống)|\b(it|cntt|sdet|soc|sap|qa|agile|product owner|scrum)\b",
    re.I,
)
EXCLUDE = re.compile(
    r"marketing|kinh doanh|\bsales\b|livestream|accountant|trợ lý|onsite japan|onsite in japan|"
    r"vận hành máy|\bcnc\b|graphic design|quảng cáo|cửa hàng",
    re.I,
)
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
        for node in candidates:
            if not isinstance(node, dict) or node.get("@type") != "JobPosting":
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
            tags = node.get("skills")
            skills = job.skills + (tags.split(",") if isinstance(tags, str) else [])
            employment = {
                "FULL_TIME": "full_time",
                "PART_TIME": "part_time",
                "INTERN": "internship",
            }
            return job.model_copy(
                update={
                    "posted_at": instant(posted),
                    "expires_at": instant(expiry, end=True),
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
    if EXCLUDE.search(job.title) or not TECH.search(job.title):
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


async def collect(source: str, out: Path, pages: int, details: int) -> bool:
    started = datetime.now(UTC)
    rows: dict[str, dict[str, object]] = {}
    errors = 0
    try:
        async with EthicalHttpClient(get_settings().scraper_user_agent) as client:
            if source == "vietnamworks":
                jobs = await VietnamWorksScraper(client).scrape(pages)
            elif source == "topcv":
                jobs = await TopCVScraper(client).scrape(pages)
            else:
                jobs = await ITViecScraper(client).scrape(pages)
            for job in jobs if source == "vietnamworks" else jobs[:details]:
                if source != "vietnamworks":
                    if not TECH.search(job.title) or EXCLUDE.search(job.title):
                        continue
                    url = urlsplit(str(job.source_url))
                    if url.scheme != "https" or url.netloc != HOSTS[source]:
                        continue
                    try:
                        html = await client.get(url._replace(query="", fragment="").geturl())
                        detail = verified_detail(job, html)
                    except httpx.HTTPStatusError as exc:
                        if exc.response.status_code in (404, 410):
                            continue
                        raise
                    except (ValueError, TypeError):
                        errors += 1
                        continue
                    if detail is None:
                        continue
                    job = detail
                data = record(job, datetime.now(UTC))
                if data is not None:
                    rows[job.platform_job_id] = data
    except Exception as exc:
        LOG.error("%s collection failed (%s)", source, type(exc).__name__)
        errors += 1
    if not rows and not errors:
        LOG.warning("%s returned no verifiable openings", source)
        errors = 1
    batch = {
        "id": str(uuid.uuid4()),
        "source": source,
        "started": started.isoformat(),
        "errors": errors,
        "rows": list(rows.values()),
    }
    # Only base64 reaches the SQL literal, including when source text contains quotes.
    payload = base64.b64encode(json.dumps(batch, ensure_ascii=False).encode()).decode()
    template = Path(__file__).with_name("hosted").joinpath("apply_job_batch.sql").read_text()
    (out / f"{source}.sql").write_text(template.replace("ENCODED_JOB_BATCH", payload))
    LOG.info("%s batch=%s eligible=%d errors=%d", source, batch["id"], len(rows), errors)
    return not errors


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path, help="New directory for this run")
    parser.add_argument("--pages", type=int, choices=range(1, 11), default=3)
    parser.add_argument("--details", type=int, choices=range(1, 101), default=40)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    results = await asyncio.gather(
        *(collect(s, args.out, args.pages, args.details) for s in SOURCES)
    )
    return 0 if all(results) else 1


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    raise SystemExit(asyncio.run(main()))
