"""Training, inference, model metadata and global feature diagnostics."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.inspection import permutation_importance
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    balanced_accuracy_score,
    brier_score_loss,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from app.features import CATEGORICAL_FEATURES, FEATURES, NUMERIC_FEATURES
from app.simulator import generate_failed_attempts

MODEL_VERSION = "pulsepay-retry-v1.0.0"


def build_pipeline() -> Pipeline:
    preprocessing = ColumnTransformer(
        transformers=[
            ("numeric", StandardScaler(), NUMERIC_FEATURES),
            ("categorical", OneHotEncoder(handle_unknown="ignore", sparse_output=False),
             CATEGORICAL_FEATURES),
        ],
        remainder="drop",
    )
    return Pipeline([
        ("preprocess", preprocessing),
        ("classifier", HistGradientBoostingClassifier(
            max_iter=220,
            learning_rate=0.06,
            max_leaf_nodes=15,
            l2_regularization=1.0,
            random_state=42,
        )),
    ])


def _baseline_from_training(frame: pd.DataFrame) -> dict[str, Any]:
    baseline: dict[str, Any] = {}
    for feature in NUMERIC_FEATURES:
        value = frame[feature].median()
        baseline[feature] = int(value) if feature in {"device_trusted", "cross_border"} else float(value)
    for feature in CATEGORICAL_FEATURES:
        baseline[feature] = str(frame[feature].mode(dropna=True).iloc[0])
    return baseline


def train_and_save(rows: int = 30_000, seed: int = 42, model_dir: str | Path = "models") -> dict[str, Any]:
    if rows < 500:
        raise ValueError("rows must be at least 500")
    data = generate_failed_attempts(rows=rows, seed=seed).sort_values("event_time")
    X = data[FEATURES].copy()
    y = data["retry_succeeded"].astype(int)
    cut = int(len(data) * 0.8)
    X_train, X_test = X.iloc[:cut], X.iloc[cut:]
    y_train, y_test = y.iloc[:cut], y.iloc[cut:]
    if y_train.nunique() < 2 or y_test.nunique() < 2:
        raise RuntimeError("Generated dataset did not contain both target classes in each split")

    model = build_pipeline()
    model.fit(X_train, y_train)
    probabilities = model.predict_proba(X_test)[:, 1]
    predictions = (probabilities >= 0.5).astype(int)
    metrics: dict[str, Any] = {
        "model_version": MODEL_VERSION,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "dataset": "synthetic_failed_payment_attempts",
        "rows_total": int(len(data)),
        "rows_train": int(len(X_train)),
        "rows_test": int(len(X_test)),
        "split": "chronological_80_20",
        "positive_rate_test": round(float(y_test.mean()), 4),
        "accuracy_at_0_5": round(float(accuracy_score(y_test, predictions)), 4),
        "balanced_accuracy_at_0_5": round(float(balanced_accuracy_score(y_test, predictions)), 4),
        "roc_auc": round(float(roc_auc_score(y_test, probabilities)), 4),
        "average_precision": round(float(average_precision_score(y_test, probabilities)), 4),
        "precision_at_0_5": round(float(precision_score(y_test, predictions, zero_division=0)), 4),
        "recall_at_0_5": round(float(recall_score(y_test, predictions, zero_division=0)), 4),
        "f1_at_0_5": round(float(f1_score(y_test, predictions, zero_division=0)), 4),
        "brier_score": round(float(brier_score_loss(y_test, probabilities)), 4),
        "data_note": "Synthetic simulator metrics only; not evidence of real-world payment performance.",
    }

    out = Path(model_dir)
    out.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, out / "retry_success.joblib")
    (out / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    (out / "baseline.json").write_text(
        json.dumps(_baseline_from_training(X_train), indent=2), encoding="utf-8"
    )

    # Global permutation importance on a chronological holdout sample.
    sample_n = min(1500, len(X_test))
    sample = X_test.iloc[:sample_n]
    labels = y_test.iloc[:sample_n]
    result = permutation_importance(
        model, sample, labels, n_repeats=5, random_state=seed, scoring="average_precision"
    )
    importance = sorted(
        [{
            "feature": FEATURES[i],
            "importance_mean": round(float(result.importances_mean[i]), 6),
            "importance_std": round(float(result.importances_std[i]), 6),
        } for i in range(len(FEATURES))],
        key=lambda row: row["importance_mean"], reverse=True,
    )
    (out / "feature_importance.json").write_text(json.dumps({
        "method": "permutation_importance_average_precision",
        "sample_rows": sample_n,
        "note": "Global diagnostic on a synthetic holdout sample; not causal explanation.",
        "features": importance,
    }, indent=2), encoding="utf-8")
    return metrics


def load_model(model_path: str | Path = "models/retry_success.joblib"):
    path = Path(model_path)
    if not path.exists():
        raise FileNotFoundError(f"Model not found at {path}. Run: python -m scripts.train_model")
    return joblib.load(path)


def load_json_artifact(path: str | Path) -> dict[str, Any]:
    artifact = Path(path)
    if not artifact.exists():
        raise FileNotFoundError(f"Artifact not found at {artifact}")
    return json.loads(artifact.read_text(encoding="utf-8"))
