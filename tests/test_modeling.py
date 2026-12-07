import json

from app.modeling import train_and_save


def test_training_writes_reproducible_model_artifacts(tmp_path):
    metrics = train_and_save(rows=1000, seed=11, model_dir=tmp_path)
    assert metrics["split"] == "chronological_80_20"
    assert 0 <= metrics["roc_auc"] <= 1
    assert 0 <= metrics["brier_score"] <= 1
    assert (tmp_path / "retry_success.joblib").exists()
    baseline = json.loads((tmp_path / "baseline.json").read_text())
    importance = json.loads((tmp_path / "feature_importance.json").read_text())
    assert "failure_code" in baseline
    assert importance["features"]
    assert "synthetic" in metrics["data_note"].lower()
