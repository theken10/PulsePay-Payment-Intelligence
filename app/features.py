"""Feature schema shared by training and online inference."""
from __future__ import annotations

import pandas as pd

NUMERIC_FEATURES = [
    "amount", "hour_utc", "attempt_count_24h", "issuer_load", "network_latency_ms",
    "device_trusted", "cross_border",
]
CATEGORICAL_FEATURES = ["currency", "merchant_category", "channel", "failure_code"]
FEATURES = NUMERIC_FEATURES + CATEGORICAL_FEATURES


def frame_from_records(records: list[dict]) -> pd.DataFrame:
    """Validate/normalise inference records into the exact training feature order."""
    frame = pd.DataFrame(records)
    missing = [name for name in FEATURES if name not in frame.columns]
    if missing:
        raise ValueError(f"Missing features: {', '.join(missing)}")
    frame = frame[FEATURES].copy()
    for name in NUMERIC_FEATURES:
        frame[name] = pd.to_numeric(frame[name], errors="raise")
    for name in CATEGORICAL_FEATURES:
        frame[name] = frame[name].astype(str)
    return frame
