"""Generate deterministic synthetic failed-payment attempts for project demos.

The generated labels reflect an explicit simulator, not a real payment network.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

FAILURE_CODES = (
    "issuer_unavailable",
    "network_timeout",
    "three_ds_timeout",
    "insufficient_funds",
    "invalid_card",
    "suspected_fraud",
)
RETRYABLE_CODES = {"issuer_unavailable", "network_timeout", "three_ds_timeout"}
MERCHANT_CATEGORIES = ("retail", "travel", "food", "subscription", "utilities")
CHANNELS = ("card", "wallet", "bank_transfer")
CURRENCIES = ("EUR", "GBP", "PLN", "AED")


def generate_failed_attempts(rows: int = 30_000, seed: int = 42) -> pd.DataFrame:
    """Create reproducible failed-attempt examples with a simulated retry outcome."""
    if rows < 500:
        raise ValueError("rows must be at least 500 to make a useful train/test split")
    rng = np.random.default_rng(seed)
    codes = rng.choice(FAILURE_CODES, size=rows, p=[0.24, 0.25, 0.12, 0.17, 0.12, 0.10])
    amount = np.clip(rng.lognormal(mean=3.5, sigma=1.0, size=rows), 1.0, 5000.0)
    hour = rng.integers(0, 24, size=rows)
    attempts = rng.integers(1, 5, size=rows)
    issuer_load = rng.beta(2.2, 3.0, size=rows)
    latency = np.clip(rng.lognormal(mean=5.7, sigma=0.65, size=rows), 20, 5000)
    device_trusted = rng.binomial(1, 0.78, size=rows)
    cross_border = rng.binomial(1, 0.22, size=rows)
    merchant = rng.choice(MERCHANT_CATEGORIES, size=rows)
    channel = rng.choice(CHANNELS, size=rows, p=[0.68, 0.20, 0.12])
    # A rolling timestamp is included so the training script can use a chronological split.
    timestamps = pd.date_range("2026-01-01", periods=rows, freq="5min", tz="UTC")

    code_effect = np.select(
        [codes == "issuer_unavailable", codes == "network_timeout", codes == "three_ds_timeout",
         codes == "insufficient_funds", codes == "invalid_card", codes == "suspected_fraud"],
        [0.72, 0.66, 0.73, 0.03, 0.01, 0.005], default=0.02,
    )
    # Transparent synthetic retry-success mechanism with interaction effects.
    logit = (
        np.log(np.clip(code_effect, 1e-4, 1 - 1e-4) / (1 - np.clip(code_effect, 1e-4, 1 - 1e-4)))
        - 1.35 * issuer_load
        - 0.00022 * latency
        - 0.42 * (attempts - 1)
        + 0.34 * device_trusted
        - 0.28 * cross_border
        - 0.00008 * amount
        + 0.13 * ((hour >= 7) & (hour <= 22)).astype(float)
    )
    probability = 1.0 / (1.0 + np.exp(-logit))
    retry_succeeded = rng.binomial(1, probability)
    df = pd.DataFrame({
        "event_time": timestamps,
        "amount": amount.round(2),
        "currency": rng.choice(CURRENCIES, size=rows),
        "hour_utc": hour,
        "attempt_count_24h": attempts,
        "issuer_load": issuer_load.round(4),
        "network_latency_ms": latency.round(1),
        "device_trusted": device_trusted.astype(int),
        "cross_border": cross_border.astype(int),
        "merchant_category": merchant,
        "channel": channel,
        "failure_code": codes,
        "retry_succeeded": retry_succeeded.astype(int),
    })
    return df
