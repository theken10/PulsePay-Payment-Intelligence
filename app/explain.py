"""Model-agnostic, single-feature baseline sensitivity for one prediction.

This is a diagnostic, not SHAP, causal attribution, or a guarantee that a
feature independently caused the outcome.
"""
from __future__ import annotations

from typing import Any

import pandas as pd

from app.features import FEATURES


def single_feature_sensitivity(model, record: dict[str, Any], baseline: dict[str, Any]) -> dict[str, Any]:
    frame = pd.DataFrame([{feature: record[feature] for feature in FEATURES}])
    actual_probability = float(model.predict_proba(frame)[0, 1])
    impacts: list[dict[str, Any]] = []

    for feature in FEATURES:
        altered = dict(record)
        altered[feature] = baseline[feature]
        changed_frame = pd.DataFrame([{name: altered[name] for name in FEATURES}])
        counterfactual_probability = float(model.predict_proba(changed_frame)[0, 1])
        impacts.append({
            "feature": feature,
            "observed_value": record[feature],
            "baseline_value": baseline[feature],
            "probability_change_vs_baseline": round(
                actual_probability - counterfactual_probability, 6
            ),
        })

    impacts.sort(key=lambda item: abs(item["probability_change_vs_baseline"]), reverse=True)
    return {
        "method": "single_feature_replacement_with_training_baseline",
        "top_sensitivities": impacts[:5],
        "caveat": (
            "Diagnostic sensitivity only: features are changed one at a time to a training-set "
            "baseline. Values are not causal effects or SHAP attributions."
        ),
    }
