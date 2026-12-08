"""Process previously acquired daily crawl leases on an operator-managed worker."""

import argparse
import asyncio
import json
from pathlib import Path
from typing import Any

from api.core.config import get_settings
from scrapers.common.http_client import EthicalHttpClient
from scripts.crawl_worker import BOARDS, process


async def render(claim: dict[str, Any], out: Path) -> None:
    source = claim["source"]
    if source not in BOARDS:
        raise ValueError("Unknown source")
    async with EthicalHttpClient(get_settings().scraper_user_agent) as client:
        statement = await process(claim, client)
    (out / f"{source}.sql").write_text(statement)


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--claims", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    claims = json.loads(args.claims.read_text())
    if not isinstance(claims, list) or len({c["source"] for c in claims}) != len(claims):
        parser.error("Expected one lease per source")
    args.out.mkdir(parents=True, exist_ok=False)
    await asyncio.gather(*(render(c, args.out) for c in claims))


if __name__ == "__main__":
    asyncio.run(main())
