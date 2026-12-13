"""Offline market quality report. Outputs aggregates only."""

import argparse
import json
from pathlib import Path
from typing import Any

from ml.market_evaluation import level_trial, salary_trial
from ml.salary.training import load_frozen_holdout, split_salary_rows
from nlp.title_normalizer import explicit_level
from scripts.import_salary_snapshot import read_snapshot


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--labels", type=Path, nargs="+")
    parser.add_argument("--cutoff", default="2026-12-12")
    parser.add_argument("--extra", action="store_true")
    args = parser.parse_args()
    rows: list[dict[str, Any]] = []
    for path in sorted(Path("data").glob("*salary_observations.csv")):
        for r in read_snapshot(path):
            values = [float(str(x)) for x in (r["salary_min"], r["salary_max"]) if x is not None]
            rows.append(
                {
                    **r,
                    "source_key": f"{r['source']}:{r['source_record_id']}",
                    "salary_midpoint": sum(values) / len(values),
                    "complete": len(values) == 2,
                    "explicit": explicit_level(str(r["title"])) == r["job_level"],
                }
            )
    frozen = load_frozen_holdout(Path("data/salary_holdout_2026-07-19.json"))
    tr, te, _ = split_salary_rows(rows, frozen)
    result: dict[str, Any] = {
        "holdout": frozen.cohort_id,
        "historical_convention": salary_trial(tr, te, extra=args.extra),
        "strict": salary_trial(
            [r for r in tr if r["complete"] and r["explicit"]],
            [r for r in te if r["complete"] and r["explicit"]],
            extra=args.extra,
        ),
    }
    if args.labels:
        labels = [row for path in args.labels for row in json.loads(path.read_text())]
        result["level"] = level_trial(labels, args.cutoff)
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
