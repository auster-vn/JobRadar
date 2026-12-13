from datetime import UTC, date, datetime

import pytest

from ml.salary.training import FrozenHoldout, build_market_benchmark_rows, split_salary_rows
from nlp.job_signals import signals
from nlp.salary_parser import parse_salary
from nlp.title_normalizer import explicit_level
from scrapers.common.validator import RawJobValidator


def test_missing_and_multilevel_are_not_middle() -> None:
    assert explicit_level("Middle Developer") == "mid"
    assert explicit_level("Senior/Middle Backend") is None
    assert explicit_level("Java Developer") is None
    rows = [{"title_normalized": "QA Engineer", "location": "Ha Noi", "salary_midpoint": 10}]
    assert build_market_benchmark_rows(rows * 4) == ([], 0)


def test_extract_only_structured_evidence() -> None:
    job = RawJobValidator(
        platform="topcv",
        platform_job_id="abc",
        title="Junior Backend Developer",
        company_name="Fixture",
        location=["Ha Noi"],
        salary_text="Up to $2000",
        posted_at=datetime(2026, 1, 1, tzinfo=UTC),
        description="Required Python and SQL. Ưu tiên Docker. Không yêu cầu JavaScript.",
        source_url="https://www.topcv.vn/abc",
    )
    features = signals(job, parse_salary(job.salary_text))
    assert features["level_source"] == "title" and features["job_level"] == "junior"
    assert "Python" in features["skills"] and "JavaScript" not in features["skills"]
    assert "Docker" in features["optional_skills"]
    assert features["pay_kind"] == "upper_bound"
    assert features["source_currency"] == "USD"
    assert "description" not in features


def test_frozen_manifest_rejects_demo_future_rows_and_duplicates() -> None:
    frozen = FrozenHoldout(
        "test", "2026-07-19T12:00:00+00:00", frozenset({"test"}), "a" * 64, "b" * 64
    )
    row = {"source_snapshot_date": date(2026, 7, 1)}
    rows = [
        {**row, "source_key": "test", "duplicate_group": "group"},
        {**row, "source_key": "repost", "duplicate_group": "group"},
        {**row, "source_key": "future", "first_seen_at": datetime(2026, 7, 20, tzinfo=UTC)},
        {**row, "source_key": "posted_late", "source_snapshot_date": date(2026, 8, 1)},
        {**row, "source_key": "train"},
    ]
    training, testing, _ = split_salary_rows(rows, frozen)
    assert [x["source_key"] for x in training] == ["train"]
    assert [x["source_key"] for x in testing] == ["test"]
    with pytest.raises(ValueError, match="Demo"):
        split_salary_rows([*rows, {**row, "source_key": "demo:mock"}], frozen)


def test_temporal_training_keys_respect_late_arrivals_and_reposts() -> None:
    from ml.salary.training import train_and_evaluate

    rows = [
        {"source_key": str(i), "source_snapshot_date": date(2026, 1, 1 + i // 50)}
        for i in range(300)
    ]
    rows[1]["first_seen_at"] = datetime(2026, 1, 5, 18, 0, tzinfo=UTC)
    rows[0]["duplicate_group"] = rows[280]["duplicate_group"] = "duplicate"
    train, test, _ = split_salary_rows(rows)
    assert rows[1] in test and rows[0] not in train
    holdout = FrozenHoldout("legacy", "2026-01-01T00:00:00+00:00", frozenset({"missing"}), "a", "b")
    assert (
        train_and_evaluate(rows, frozen_holdout=holdout)["reason"]
        == "holdout_incompatible_with_eligible_rows"
    )
