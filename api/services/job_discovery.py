from sqlalchemy import ColumnElement, SQLColumnExpression, String, func, or_

from api.models import Job
from nlp.location_normalizer import normalize_location

VI_GROUPS = (
    "àáảãạăằắẳẵặâầấẩẫậ",
    "èéẻẽẹêềếểễệ",
    "ìíỉĩị",
    "òóỏõọôồốổỗộơờớởỡợ",
    "ùúủũụưừứửữự",
    "ỳýỷỹỵ",
    "đ",
)
VI_FROM = "".join(VI_GROUPS)
VI_TO = "".join(letter * len(group) for letter, group in zip("aeiouyd", VI_GROUPS, strict=True))

FOLD_TABLE = str.maketrans(VI_FROM, VI_TO)


def fold_query(value: str) -> str:
    return value.strip().lower().translate(FOLD_TABLE)


def fold_column(value: SQLColumnExpression[str | None]) -> ColumnElement[str]:
    return func.translate(func.lower(value), VI_FROM + VI_FROM.upper(), VI_TO * 2, type_=String)


def open_job_filters(level: str | None, location: str | None) -> list[ColumnElement[bool]]:
    filters: list[ColumnElement[bool]] = [
        Job.is_active.is_(True),
        Job.platform != "demo",
        or_(Job.expires_at.is_(None), Job.expires_at > func.now()),
        or_(Job.posted_at.is_(None), Job.posted_at <= func.now()),
    ]
    if level:
        filters.append(Job.job_level == level)
    if location:
        market = normalize_location(location)
        places = [location, market] if market and market != location else [location]
        filters.append(Job.location.overlap(places))
    return filters
