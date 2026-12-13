"""Extract bounded structured evidence without persisting full third-party postings."""

import hashlib
import re
from typing import Any

from nlp.experience_parser import parse_experience_years
from nlp.salary_parser import USD_TO_VND, SalaryRange
from nlp.skill_extractor import extract_skills
from nlp.title_normalizer import explicit_level
from scrapers.common.validator import RawJobValidator


def signals(job: RawJobValidator, pay: SalaryRange) -> dict[str, Any]:
    description = (job.description or "")[:16000]
    required = list(dict.fromkeys(job.skills))
    optional: list[str] = []
    for line in re.split(r"[\n;•]|(?<=\.)\s+", description):
        clean = re.sub(
            r"(?i)(?:không (?:yêu cầu|cần)|no experience (?:with|in)|not required).*$", "", line
        )
        found = extract_skills(clean)
        required.extend(found.required)
        optional.extend(found.nice_to_have)
    if not required:
        required = extract_skills(job.title).required
    skills = list(dict.fromkeys(required))[:80]
    lower, upper = job.experience_years_min, job.experience_years_max
    if lower is None and upper is None and description:
        lower, upper = parse_experience_years(description)
    level = job.job_level or explicit_level(job.title)
    text = job.salary_text or ""
    period = "year" if re.search(r"/(?:năm|year)|per year|hàng năm", text, re.I) else "month"
    kind = "missing"
    if pay.min_vnd and pay.max_vnd:
        kind = "fixed" if pay.min_vnd == pay.max_vnd else "range"
    elif pay.min_vnd or pay.max_vnd:
        kind = "lower_bound" if pay.min_vnd else "upper_bound"
    elif re.search("sign in|đăng nhập", text, re.I):
        kind = "hidden"
    elif re.search("thoả thuận|thỏa thuận|thương lượng|negotiab|competitive", text, re.I):
        kind = "negotiable"
    elif text:
        kind = "unparsed"
    return {
        "feature_version": "signals-v2",
        "job_level": level,
        "level_source": "board" if job.job_level else "title" if level else "unknown",
        "skills": skills,
        "optional_skills": sorted(set(optional).difference(skills))[:80],
        "description_hash": hashlib.sha256(description.encode()).hexdigest()
        if description
        else None,
        "experience_years_min": lower,
        "experience_years_max": upper,
        "pay_kind": kind,
        "source_currency": pay.source_currency if pay.min_vnd or pay.max_vnd else None,
        "source_period": period if pay.min_vnd or pay.max_vnd else None,
        "fx_policy": f"USD_VND_fixed_{USD_TO_VND}" if pay.source_currency == "USD" else None,
        "salary_negotiable": kind == "negotiable",
    }
