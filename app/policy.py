"""Deterministic advisory retry policy. It never initiates a payment retry."""
from __future__ import annotations

RETRYABLE_FAILURE_CODES = {"issuer_unavailable", "network_timeout", "three_ds_timeout"}
MAX_ATTEMPTS_24H = 3
RETRY_THRESHOLD = 0.70
REVIEW_THRESHOLD = 0.45


def decide_retry(failure_code: str, attempt_count_24h: int, retry_success_probability: float) -> dict:
    if failure_code not in RETRYABLE_FAILURE_CODES:
        return {"decision": "do_not_retry", "reason": "failure_code_is_not_retryable"}
    if attempt_count_24h >= MAX_ATTEMPTS_24H:
        return {"decision": "manual_review", "reason": "retry_attempt_cap_reached"}
    if retry_success_probability >= RETRY_THRESHOLD:
        return {"decision": "recommend_retry", "reason": "predicted_retry_success_above_threshold"}
    if retry_success_probability >= REVIEW_THRESHOLD:
        return {"decision": "manual_review", "reason": "prediction_in_uncertain_band"}
    return {"decision": "do_not_retry", "reason": "predicted_retry_success_below_threshold"}
