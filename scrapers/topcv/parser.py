import re
from datetime import UTC, datetime, timedelta
from urllib.parse import urljoin, urlsplit, urlunsplit

from bs4 import BeautifulSoup, Tag

from nlp.experience_parser import parse_experience_years
from scrapers.common.validator import RawJobValidator

BASE_URL = "https://www.topcv.vn"


def _text(node: Tag | None) -> str:
    return " ".join(node.stripped_strings) if node else ""


def _canonical_url(value: str) -> str:
    parts = urlsplit(urljoin(BASE_URL, value))
    return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))


def _relative_posted_at(value: str, now: datetime) -> datetime:
    lowered = value.casefold()
    if "hôm nay" in lowered or "vừa" in lowered:
        return now
    match = re.search(r"(\d+)\s*(phút|giờ|ngày|tuần|tháng)", lowered)
    if not match:
        return now
    count = int(match.group(1))
    unit = match.group(2)
    if unit == "phút":
        return now - timedelta(minutes=count)
    if unit == "giờ":
        return now - timedelta(hours=count)
    if unit == "ngày":
        return now - timedelta(days=count)
    if unit == "tuần":
        return now - timedelta(weeks=count)
    return now - timedelta(days=30 * count)


def _job_link(card: Tag, job_id: str) -> tuple[Tag, str] | None:
    if not job_id.isascii() or not job_id.isdecimal():
        return None
    for node in card.select("h3.title a[href]"):
        href = node.get("href")
        if not isinstance(href, str):
            continue
        url = _canonical_url(href)
        parsed = urlsplit(url)
        if parsed.scheme != "https" or parsed.netloc != "www.topcv.vn":
            continue
        if (parsed.path.startswith("/viec-lam/") and parsed.path.endswith(f"/{job_id}.html")) or (
            parsed.path.startswith("/brand/")
            and "/tuyen-dung/" in parsed.path
            and parsed.path.endswith(f"-j{job_id}.html")
        ):
            return node, url
    return None


def _experience(value: str) -> tuple[int | None, int | None]:
    under = re.search(r"dưới\s+(\d+)\s*năm", value, re.I)
    if under:
        return 0, int(under.group(1))
    return parse_experience_years(value, allow_bare=True)


def parse_listing(html: str, *, now: datetime | None = None) -> list[RawJobValidator]:
    soup = BeautifulSoup(html, "html.parser")
    timestamp = now or datetime.now(UTC)
    jobs: list[RawJobValidator] = []
    main = soup.select_one(".job-list-search-result")
    for card in (main or soup).select(".job-item-search-result[data-job-id]"):
        job_id = card.get("data-job-id")
        if not isinstance(job_id, str):
            continue
        link = _job_link(card, job_id)
        company_node = card.select_one(".company-name")
        if not link or not company_node:
            continue
        anchor, source_url = link
        title_node = anchor.select_one("span") or anchor

        logo = card.select_one(".avatar img")
        logo_url = logo.get("data-src") or logo.get("src") if logo else None
        locations = [
            re.sub(r"\s*\(mới\)\s*$", "", _text(node), flags=re.I)
            for node in card.select(".city-text")
            if _text(node)
        ]
        experience_text = _text(card.select_one("label.exp"))
        experience_min, experience_max = _experience(experience_text)
        posted_text = _text(card.select_one(".box-icon label.address"))
        jobs.append(
            RawJobValidator(
                platform="topcv",
                it_category=main is not None,
                platform_job_id=job_id.strip(),
                source_url=source_url,
                title=_text(title_node),
                company_name=_text(company_node),
                company_logo_url=logo_url if isinstance(logo_url, str) else None,
                salary_text=_text(card.select_one("label.salary span")) or None,
                location=list(dict.fromkeys(locations)),
                job_type="full_time",
                posted_at=_relative_posted_at(posted_text, timestamp),
                experience_years_min=experience_min,
                experience_years_max=experience_max,
            )
        )
    return jobs


def listing_page_count(html: str) -> int:
    soup = BeautifulSoup(html, "html.parser")
    value = _text(soup.select_one("#job-listing-paginate-text"))
    match = re.search(r"/\s*(\d+)\s*trang", value, re.I)
    return max(1, int(match.group(1))) if match else 1
