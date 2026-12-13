from ml.market_evaluation import (
    level_document,
    level_trial,
    release_eligible,
    score_salary,
    weekly_forecast,
)


def test_levels_remove_disclosed_label_and_money() -> None:
    doc = level_document({"title": "Senior Tester - Lương 30 triệu", "years": None})
    assert "Senior" not in doc and "triệu" not in doc and "unknown" in doc
    assert level_trial([], "2026-12-12") == {"status": "insufficient_data"}


def test_incomplete_weeks_abstain() -> None:
    assert weekly_forecast([2] * 7 + [None]) == {"status": "insufficient_history"}
    assert weekly_forecast([2] * 8)["next"] == 2


def test_release_requires_two_independent_supported_windows() -> None:
    result = score_salary([10, 12, 10], [10, 10, 10], ["A", "A", "B"])
    assert result["macro_mape"] == 0.05
    base = {"mape": 0.14, "macro_mape": 0.14, "mae_vnd": 2}
    scores = {k: base for k in ("global", "shrinkage", "segment")}
    scores["model"] = result
    first = {
        "verified": True,
        "start": "2027-01",
        "end": "2027-01",
        "test_groups": 5,
        "test": 60,
        "groups_with_support": 5,
        "scores": scores,
    }
    last = {**first, "start": "2027-02", "end": "2027-02"}
    assert not release_eligible([first, first], "model")
    assert not release_eligible([first, {**last, "verified": False}], "model")
    assert release_eligible([first, last], "model")
