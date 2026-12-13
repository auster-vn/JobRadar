"""CPU-only experiments. No promotion or inference side effects."""

import re
from collections import Counter, defaultdict
from collections.abc import Sequence
from statistics import mean, median
from typing import Any

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import classification_report

from nlp.title_normalizer import LEVEL_PATTERNS

Row = dict[str, Any]


def level_document(row: Row) -> str:
    """Remove known label words and compensation from the input to the weak-label task."""
    title = re.sub(r"(?i)(?:salary|up ?to|lương|thu nhập|bonus|[$]|usd).*", "", row["title"])
    for pattern, _ in LEVEL_PATTERNS:
        title = re.sub(pattern, " ", title, flags=re.I)
    title = re.sub(r"\b(mid|middle)\b|\d+", " ", title, flags=re.I)
    years = "unknown" if row.get("years") is None else str(min(12, int(row["years"])))
    return " ".join([title, "years_" + years, *(row.get("skills") or [])])


def level_trial(rows: list[Row], cutoff: str) -> Row:
    test = [r for r in rows if r["day"] >= cutoff and r["level"]]
    held_firms = {r["firm"] for r in test}
    train = [r for r in rows if r["day"] < cutoff and r["level"] and r["firm"] not in held_firms]
    if not test or len({r["level"] for r in train}) < 2:
        return {"status": "insufficient_data"}
    encoder = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), min_df=2, sublinear_tf=True)
    features = encoder.fit_transform(map(level_document, train))
    model = LogisticRegression(class_weight="balanced", C=3, max_iter=400, random_state=42)
    model.fit(features, [r["level"] for r in train])
    prob = model.predict_proba(encoder.transform(map(level_document, test)))
    labels = [r["level"] for r in test]
    predictions = model.classes_[prob.argmax(axis=1)]
    report = classification_report(labels, predictions, output_dict=True, zero_division=0)
    accepted = prob.max(axis=1) >= 0.90
    return {
        "status": "shadow",
        "label_type": "observed_or_title",
        "cutoff": cutoff,
        "train": len(train),
        "test": len(test),
        "held_out_companies": len(held_firms),
        "macro_f1": float(report["macro avg"]["f1-score"]),
        "predictions_above_090": int(accepted.sum()),
        "precision_above_090": float(np.mean(predictions[accepted] == np.array(labels)[accepted]))
        if accepted.any()
        else None,
        "by_level": {x: report[x] for x in sorted(set(labels))},
        "reason": "Independent verified labels required before promotion",
    }


def score_salary(pred: Sequence[float], truth: Sequence[float], groups: Sequence[str]) -> Row:
    by_group: dict[str, list[float]] = defaultdict(list)
    errors = []
    for value, actual, group in zip(pred, truth, groups, strict=True):
        error = abs(float(value) - actual)
        errors.append(error)
        by_group[group].append(error / actual)
    return {
        "mape": mean(e / y for e, y in zip(errors, truth, strict=True)),
        "macro_mape": mean(mean(v) for v in by_group.values()),
        "mae_vnd": round(mean(errors)),
        "p90_ape": float(np.quantile([e / y for e, y in zip(errors, truth, strict=True)], 0.9)),
    }


def salary_trial(train: list[Row], test: list[Row], *, extra: bool = False) -> Row:
    """Each partition defines its own targets. Use only cohort features at inference."""
    from sklearn.feature_extraction import DictVectorizer
    from xgboost import XGBRegressor

    from ml.salary.training import build_market_benchmark_rows

    tr, n_train = build_market_benchmark_rows(train)
    te, n_test = build_market_benchmark_rows(test)
    if not te or len(tr) < 30:
        return {"status": "insufficient_data", "groups": n_test, "test": len(te)}
    y = [float(r["salary_midpoint"]) for r in tr]
    truth = [float(r["salary_midpoint"]) for r in te]
    groups = [r["benchmark_segment"] for r in te]
    medians = {r["benchmark_segment"]: float(r["salary_midpoint"]) for r in tr}
    counts = Counter(r["benchmark_segment"] for r in tr)
    months: dict[str, set[str]] = defaultdict(set)
    parents: dict[str, list[float]] = defaultdict(list)
    for row in tr:
        group = row["benchmark_segment"]
        months[group].add(str(row["source_snapshot_date"])[:7])
        parents[group.rsplit("|", 1)[0]].append(float(row["salary_midpoint"]))
    global_value = median(y)
    flat = [global_value] * len(groups)
    base = [medians.get(g, global_value) for g in groups]
    shrunk = [
        (counts[g] * v + 10 * median(parents.get(g.rsplit("|", 1)[0], [global_value])))
        / (counts[g] + 10)
        for g, v in zip(groups, base, strict=True)
    ]

    def vector(row: Row) -> dict[str, str]:
        role, level, city = row["benchmark_segment"].split("|", 2)
        return dict(role=role, level=level, city=city)

    encoder = DictVectorizer(sparse=False)
    x = encoder.fit_transform([vector(r) for r in tr])
    z = encoder.transform([vector(r) for r in te])
    models: dict[str, Any] = {
        "xgb_quantile": XGBRegressor(
            objective="reg:quantileerror",
            quantile_alpha=0.5,
            max_depth=3,
            n_estimators=120,
            learning_rate=0.05,
            n_jobs=2,
            random_state=42,
        )
    }
    if extra:
        from catboost import CatBoostRegressor  # type: ignore[import-not-found]
        from lightgbm import LGBMRegressor  # type: ignore[import-not-found]

        models.update(
            {
                "catboost": CatBoostRegressor(
                    iterations=120,
                    depth=4,
                    loss_function="MAE",
                    allow_writing_files=False,
                    verbose=False,
                    thread_count=2,
                    random_seed=42,
                ),
                "lightgbm": LGBMRegressor(
                    objective="quantile",
                    alpha=0.5,
                    n_estimators=120,
                    num_leaves=8,
                    verbosity=-1,
                    n_jobs=2,
                    random_state=42,
                ),
            }
        )
    predictions = {"global": flat, "segment": base, "shrinkage": shrunk}
    for name, model in models.items():
        model.fit(x, np.log1p(y))
        predictions[name] = np.expm1(model.predict(z)).tolist()
    scores = {name: score_salary(p, truth, groups) for name, p in predictions.items()}
    return {
        "status": "shadow",
        "train": len(tr),
        "train_groups": n_train,
        "test": len(te),
        "test_groups": n_test,
        "groups_with_support": sum(counts[g] >= 30 and len(months[g]) >= 3 for g in set(groups)),
        "scores": scores,
        "reason": "Needs independent forward windows and support",
    }


def release_eligible(windows: list[Row], model: str) -> bool:
    """Require a pair of distinct, consecutive evaluated windows with verified provenance."""
    if len(windows) < 2 or not windows[-2].get("end") or not windows[-1].get("start"):
        return False
    if windows[-2]["end"] >= windows[-1]["start"]:
        return False
    for w in windows[-2:]:
        if not w.get("verified") or w["test_groups"] < 5 or w["test"] < 50:
            return False
        if w["groups_with_support"] != w["test_groups"] or model not in w["scores"]:
            return False
        result = w["scores"][model]
        refs = [w["scores"][name] for name in ("segment", "shrinkage", "global")]
        if not (
            result["mape"] <= 0.15
            and result["macro_mape"] <= 0.95 * min(r["macro_mape"] for r in refs)
            and result["mae_vnd"] <= min(r["mae_vnd"] for r in refs)
        ):
            return False
    return True


def weekly_forecast(weeks: list[int | None]) -> Row:
    """Backtest the last week against a moving mean, only for contiguous complete weeks."""
    if len(weeks) < 8 or any(v is None for v in weeks[-8:]):
        return {"status": "insufficient_history"}
    y = [int(v) for v in weeks[-8:] if v is not None]
    naive = mean(abs(y[i] - y[i - 1]) for i in range(4, 8))
    rolling = mean(abs(y[i] - mean(y[i - 4 : i])) for i in range(4, 8))
    return {
        "status": "shadow",
        "mae_last": naive,
        "mae_rolling": rolling,
        "next": round(mean(y[-4:]) if rolling < naive else y[-1]),
    }
