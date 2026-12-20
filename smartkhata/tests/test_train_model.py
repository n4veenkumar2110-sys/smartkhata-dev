"""Tests for chronological ML training, model comparison, and artifact serialization."""

from pathlib import Path

from app.ml.make_synthetic import make_customers, simulate
from app.ml.train_model import train_and_evaluate


def test_train_and_evaluate_creates_artifacts_and_beats_baseline(tmp_path: Path) -> None:
    """Verify training saves model/report, evaluates all 4 models, and beats baseline."""
    csv_path = tmp_path / "synthetic_sample.csv"
    df = simulate(make_customers(40), months=12)
    df.to_csv(csv_path, index=False)

    report = train_and_evaluate(csv_path, tmp_path)

    assert (tmp_path / "late_model.joblib").is_file()
    assert (tmp_path / "model_report.json").is_file()

    expected_models = {
        "baseline_majority",
        "logistic_regression",
        "random_forest",
        "gradient_boosting",
    }
    assert set(report["models"].keys()) == expected_models

    for metrics in report["models"].values():
        assert "accuracy" in metrics
        assert "precision_late" in metrics
        assert "recall_late" in metrics
        assert "roc_auc" in metrics
        cm = metrics["confusion_matrix"]
        assert len(cm) == 2
        assert all(len(row) == 2 for row in cm)

    best_model = report["best_model"]
    assert best_model in expected_models - {"baseline_majority"}
    assert report["models"][best_model]["roc_auc"] > 0.5
    assert report["roc_auc_improvement"] > 0
    assert report["train_rows"] > 0
    assert report["test_rows"] > 0
