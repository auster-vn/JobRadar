"""Bundle the Python collector's normalization rules and SQL for the hosted Edge Function."""

import json
from pathlib import Path

from nlp.location_normalizer import _CANONICAL_CITIES
from nlp.title_normalizer import LEVEL_PATTERNS, ROLE_PATTERNS
from scrapers.vietnamworks.parser import IT_FUNCTIONS
from scrapers.vietnamworks.scraper import RETRIEVE_FIELDS
from scripts.daily_it_ingestion import EXCLUDE, TECH

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    transaction = (ROOT / "scripts/hosted/apply_job_batch.sql").read_text().strip()
    assert transaction.startswith("BEGIN;") and transaction.endswith("COMMIT;")
    assets = {
        "sql": transaction.removeprefix("BEGIN;").removesuffix("COMMIT;").strip(),
        "roles": ROLE_PATTERNS,
        "levels": LEVEL_PATTERNS,
        "cities": _CANONICAL_CITIES,
        "tech": TECH.pattern,
        "exclude": EXCLUDE.pattern,
        "functions": sorted(IT_FUNCTIONS),
        "fields": RETRIEVE_FIELDS,
    }
    path = ROOT / "supabase/functions/daily-scrape/assets.json"
    path.write_text(json.dumps(assets, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
