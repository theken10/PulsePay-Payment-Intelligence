from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path

import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse

from app.explain import single_feature_sensitivity
from app.modeling import MODEL_VERSION, load_json_artifact, load_model
from app.monitoring import population_stability_index
from app.persistence import DuplicateEventConflict, EventNotFound, EventStore, InvalidStoredPrediction
from app.policy import decide_retry
from app.schemas import BatchScoreRequest, OutcomeRequest, PSIRequest, RetryScoreRequest

BASE_DIR = Path(__file__).resolve().parent.parent
MODEL_PATH = Path(os.getenv("PULSEPAY_MODEL_PATH", str(BASE_DIR / "models/retry_success.joblib")))
METRICS_PATH = MODEL_PATH.parent / "metrics.json"
BASELINE_PATH = MODEL_PATH.parent / "baseline.json"
DB_PATH = Path(os.getenv("PULSEPAY_DB_PATH", str(BASE_DIR / "data/pulsepay.db")))
WEB_PATH = BASE_DIR / "web" / "index.html"

app = FastAPI(
    title="PulsePay Payment Intelligence API",
    version="1.0.0",
    description=(
        "Synthetic-data engineering demo for payment retry-success scoring, event ingestion, "
        "explainability and drift monitoring. No payment is ever executed."
    ),
)


@lru_cache(maxsize=1)
def _cached_model(model_path: str, modified_ns: int):
    # Including mtime lets local retraining refresh the in-process model on next request.
    return load_model(model_path)


def _get_model():
    try:
        return _cached_model(str(MODEL_PATH), MODEL_PATH.stat().st_mtime_ns)
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=503,
            detail="Model not trained. Run: python -m scripts.train_model --rows 30000",
        ) from exc


def _score(item: RetryScoreRequest, model, include_explanation: bool = True) -> dict:
    record = item.model_features()
    probability = float(model.predict_proba(pd.DataFrame([record]))[0, 1])
    result = {
        "payment_id": item.payment_id,
        "retry_success_probability": round(probability, 4),
        **decide_retry(item.failure_code, item.attempt_count_24h, probability),
        "model_version": MODEL_VERSION,
        "execution_status": "not_executed",
        "notice": "Advisory simulation only. PulsePay never initiates or retries a payment.",
    }
    if include_explanation and BASELINE_PATH.exists():
        baseline = load_json_artifact(BASELINE_PATH)
        result["explanation"] = single_feature_sensitivity(model, record, baseline)
    return result


@lru_cache(maxsize=4)
def _event_store(path: str) -> EventStore:
    return EventStore(path)


def _store() -> EventStore:
    return _event_store(str(DB_PATH))


@app.get("/", include_in_schema=False)
def dashboard():
    if not WEB_PATH.exists():
        raise HTTPException(status_code=404, detail="Dashboard assets not found")
    return FileResponse(WEB_PATH)


@app.get("/health")
def health():
    return {
        "status": "ok",
        "model_available": MODEL_PATH.exists(),
        "model_version": MODEL_VERSION,
        "event_store": "sqlite",
        "streaming": "optional-kafka-compatible",
    }


@app.post("/v1/retry/score")
def score_retry(item: RetryScoreRequest):
    return _score(item, _get_model())


@app.post("/v1/retry/score-batch")
def score_retry_batch(request: BatchScoreRequest):
    model = _get_model()
    return {
        "items": [_score(item, model, include_explanation=False) for item in request.items],
        "count": len(request.items),
        "notice": "Batch results are advisory; no payment actions are executed.",
    }


@app.post("/v1/events/ingest", status_code=201)
def ingest_event(item: RetryScoreRequest):
    model = _get_model()
    score = _score(item, model)
    payload = item.model_dump(mode="json")
    try:
        stored, replayed = _store().insert_or_get(payload, score)
    except DuplicateEventConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {**stored, "replayed": replayed}


@app.get("/v1/events")
def list_events(limit: int = Query(default=50, ge=1, le=200)):
    rows = _store().list_recent(limit=limit)
    return {"items": rows, "count": len(rows)}


@app.get("/v1/events/{payment_id}")
def get_event(payment_id: str):
    record = _store().get(payment_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Payment event not found")
    return record


@app.get("/v1/operations/summary")
def operations_summary():
    return _store().summary()


@app.post("/v1/events/{payment_id}/outcome")
def record_outcome(payment_id: str, outcome: OutcomeRequest):
    try:
        record, replayed = _store().record_outcome(payment_id, outcome.retry_succeeded)
    except EventNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except DuplicateEventConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {**record, "replayed": replayed}


@app.get("/v1/monitor/performance")
def monitor_performance():
    """Measure predictions against delayed outcomes entered into this demo ledger."""
    from sklearn.metrics import (
        accuracy_score, average_precision_score, brier_score_loss,
        f1_score, precision_score, recall_score, roc_auc_score,
    )

    try:
        rows = _store().labelled_predictions()
    except InvalidStoredPrediction as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    count = len(rows)
    if count < 30:
        return {
            "status": "insufficient_feedback",
            "labelled_events": count,
            "minimum_recommended_sample": 30,
            "note": "Collect more observed outcomes before interpreting model-quality metrics.",
        }
    labels = [row["label"] for row in rows]
    probabilities = [row["probability"] for row in rows]
    predictions = [1 if value >= 0.5 else 0 for value in probabilities]
    has_two_classes = len(set(labels)) == 2
    return {
        "status": "measured_on_recorded_feedback",
        "labelled_events": count,
        "positive_rate": round(sum(labels) / count, 4),
        "accuracy_at_0_5": round(float(accuracy_score(labels, predictions)), 4),
        "precision_at_0_5": round(float(precision_score(labels, predictions, zero_division=0)), 4),
        "recall_at_0_5": round(float(recall_score(labels, predictions, zero_division=0)), 4),
        "f1_at_0_5": round(float(f1_score(labels, predictions, zero_division=0)), 4),
        "roc_auc": round(float(roc_auc_score(labels, probabilities)), 4) if has_two_classes else None,
        "average_precision": round(float(average_precision_score(labels, probabilities)), 4),
        "brier_score": round(float(brier_score_loss(labels, probabilities)), 4),
        "note": "Metrics reflect only the outcomes recorded in this local demo ledger.",
    }


@app.get("/v1/model/metrics")
def model_metrics():
    if not METRICS_PATH.exists():
        raise HTTPException(status_code=404, detail="No training metrics found. Train the model first.")
    return json.loads(METRICS_PATH.read_text(encoding="utf-8"))


@app.get("/v1/model/feature-importance")
def feature_importance():
    path = MODEL_PATH.parent / "feature_importance.json"
    if not path.exists():
        raise HTTPException(status_code=404, detail="No feature importance artifact. Train the model first.")
    return json.loads(path.read_text(encoding="utf-8"))


@app.post("/v1/monitor/psi")
def monitor_psi(payload: PSIRequest):
    try:
        value = population_stability_index(payload.expected, payload.actual, payload.bins)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    band = "stable" if value < 0.10 else "watch" if value < 0.25 else "investigate"
    return {
        "psi": round(value, 5),
        "interpretation": band,
        "note": "Illustrative PSI thresholds; investigate feature context before taking action.",
    }
