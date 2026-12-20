"""Time-split ML training, model comparison, and serialization for SmartKhata."""

import json
import sys
from pathlib import Path
from typing import Any

import joblib
import pandas as pd
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from app.ml.features import FEATURES


def train_and_evaluate(csv_path: Path, out_dir: Path) -> dict[str, Any]:
    """Train four classifiers on a chronological split, compare metrics, and save the best."""
    df = pd.read_csv(csv_path).sort_values("day").reset_index(drop=True)

    # Split strictly by time quantile so future credit records never leak into training.
    cut = df["day"].quantile(0.8)
    train = df[df["day"] <= cut]
    test = df[df["day"] > cut]

    x_train = train[FEATURES].to_numpy()
    y_train = train["late"].to_numpy()
    x_test = test[FEATURES].to_numpy()
    y_test = test["late"].to_numpy()

    candidates: dict[str, Any] = {
        "baseline_majority": DummyClassifier(strategy="most_frequent"),
        "logistic_regression": make_pipeline(
            StandardScaler(),
            LogisticRegression(max_iter=1000, class_weight="balanced"),
        ),
        "random_forest": RandomForestClassifier(
            n_estimators=200,
            max_depth=8,
            min_samples_leaf=5,
            class_weight="balanced",
            random_state=42,
            n_jobs=1,
        ),
        "gradient_boosting": GradientBoostingClassifier(
            n_estimators=150,
            max_depth=3,
            random_state=42,
        ),
    }

    metrics: dict[str, dict[str, Any]] = {}
    for name, model in candidates.items():
        model.fit(x_train, y_train)
        pred = model.predict(x_test)
        if name == "baseline_majority":
            auc = 0.5
        else:
            probs = model.predict_proba(x_test)[:, 1]
            auc = float(roc_auc_score(y_test, probs))

        metrics[name] = {
            "accuracy": round(float(accuracy_score(y_test, pred)), 4),
            "precision_late": round(float(precision_score(y_test, pred, zero_division=0)), 4),
            "recall_late": round(float(recall_score(y_test, pred, zero_division=0)), 4),
            "roc_auc": round(auc, 4),
            "confusion_matrix": confusion_matrix(y_test, pred, labels=[0, 1]).tolist(),
        }

    non_baseline = [name for name in candidates if name != "baseline_majority"]
    best_name = max(non_baseline, key=lambda name: metrics[name]["roc_auc"])

    out_dir.mkdir(parents=True, exist_ok=True)
    joblib.dump(
        {"model": candidates[best_name], "features": FEATURES, "name": best_name},
        out_dir / "late_model.joblib",
    )

    best_auc = float(metrics[best_name]["roc_auc"])
    report: dict[str, Any] = {
        "best_model": best_name,
        "train_rows": len(train),
        "test_rows": len(test),
        "roc_auc_improvement": round(best_auc - 0.5, 3),
        "models": metrics,
    }
    (out_dir / "model_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main() -> None:
    """Run CLI training against the synthetic CSV and print the comparison report."""
    default_dir = Path(__file__).resolve().parent
    csv_path = (
        Path(sys.argv[1])
        if len(sys.argv) > 1
        else default_dir / "synthetic_credit_history.csv"
    )
    report = train_and_evaluate(csv_path, default_dir)
    print(json.dumps(report, indent=2))
    print(f"Best model: {report['best_model']}")


if __name__ == "__main__":
    main()
