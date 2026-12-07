"""Populate the local event ledger with generated events and delayed outcomes."""
from __future__ import annotations

import argparse

import pandas as pd

from app.features import FEATURES
from app.modeling import MODEL_VERSION, load_model
from app.persistence import EventStore
from app.policy import decide_retry
from app.schemas import RetryScoreRequest
from app.simulator import generate_failed_attempts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", type=int, default=500)
    parser.add_argument("--seed", type=int, default=2027)
    parser.add_argument("--model", default="models/retry_success.joblib")
    parser.add_argument("--db", default="data/pulsepay.db")
    args = parser.parse_args()
    if args.rows < 30:
        parser.error("--rows must be at least 30")

    data = generate_failed_attempts(rows=max(args.rows, 500), seed=args.seed).head(args.rows)
    model = load_model(args.model)
    store = EventStore(args.db)
    inserted = 0
    for index, row in enumerate(data.to_dict(orient="records"), start=1):
        payment_id = f"feedback-{args.seed}-{index:07d}"
        payload = {
            "payment_id": payment_id,
            "amount": float(row["amount"]),
            "currency": str(row["currency"]),
            "hour_utc": int(row["hour_utc"]),
            "attempt_count_24h": int(row["attempt_count_24h"]),
            "issuer_load": float(row["issuer_load"]),
            "network_latency_ms": float(row["network_latency_ms"]),
            "device_trusted": bool(row["device_trusted"]),
            "cross_border": bool(row["cross_border"]),
            "merchant_category": str(row["merchant_category"]),
            "channel": str(row["channel"]),
            "failure_code": str(row["failure_code"]),
        }
        request = RetryScoreRequest.model_validate(payload)
        features = pd.DataFrame([{name: request.model_features()[name] for name in FEATURES}])
        probability = float(model.predict_proba(features)[0, 1])
        score = {
            "payment_id": payment_id,
            "retry_success_probability": round(probability, 4),
            **decide_retry(request.failure_code, request.attempt_count_24h, probability),
            "model_version": MODEL_VERSION,
            "execution_status": "not_executed",
        }
        _, replayed = store.insert_or_get(payload, score)
        _, outcome_replayed = store.record_outcome(payment_id, bool(row["retry_succeeded"]))
        if not replayed:
            inserted += 1
        if outcome_replayed:
            # A deterministic run should be reproducible and idempotent.
            continue

    print({
        "generated_rows": args.rows,
        "new_events_inserted": inserted,
        "labelled_events_total": len(store.labelled_predictions()),
        "database": args.db,
        "warning": "All event features and outcomes are synthetic simulator data.",
    })


if __name__ == "__main__":
    main()
