from app.policy import decide_retry


def test_non_retryable_failure_is_never_recommended():
    result = decide_retry("insufficient_funds", 1, 0.99)
    assert result["decision"] == "do_not_retry"


def test_attempt_cap_forces_manual_review():
    result = decide_retry("network_timeout", 3, 0.95)
    assert result["decision"] == "manual_review"


def test_high_probability_is_advisory_recommendation():
    result = decide_retry("issuer_unavailable", 1, 0.81)
    assert result["decision"] == "recommend_retry"


def test_uncertain_band_requires_review():
    result = decide_retry("three_ds_timeout", 1, 0.55)
    assert result["decision"] == "manual_review"
