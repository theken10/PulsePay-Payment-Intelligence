from fastapi.testclient import TestClient

import app.main as main
from app.modeling import train_and_save


def payload():
    return {
        "payment_id": "pay_demo_001", "amount": 125.50, "currency": "EUR", "hour_utc": 14,
        "attempt_count_24h": 1, "issuer_load": 0.35, "network_latency_ms": 420,
        "device_trusted": True, "cross_border": False, "merchant_category": "retail",
        "channel": "card", "failure_code": "issuer_unavailable",
    }


def client_with_model(tmp_path, monkeypatch):
    model_dir = tmp_path / "models"
    train_and_save(rows=1200, seed=19, model_dir=model_dir)
    monkeypatch.setattr(main, "MODEL_PATH", model_dir / "retry_success.joblib")
    monkeypatch.setattr(main, "METRICS_PATH", model_dir / "metrics.json")
    monkeypatch.setattr(main, "BASELINE_PATH", model_dir / "baseline.json")
    monkeypatch.setattr(main, "DB_PATH", tmp_path / "events.db")
    main._cached_model.cache_clear()
    return TestClient(main.app)


def test_health_endpoint():
    with TestClient(main.app) as client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_score_endpoint_returns_probability_policy_and_explanation(tmp_path, monkeypatch):
    with client_with_model(tmp_path, monkeypatch) as client:
        response = client.post("/v1/retry/score", json=payload())
    assert response.status_code == 200
    body = response.json()
    assert 0 <= body["retry_success_probability"] <= 1
    assert body["execution_status"] == "not_executed"
    assert body["explanation"]["method"].startswith("single_feature")
    assert body["explanation"]["caveat"]


def test_event_ingestion_is_idempotent_and_conflicts_on_changed_payload(tmp_path, monkeypatch):
    with client_with_model(tmp_path, monkeypatch) as client:
        first = client.post("/v1/events/ingest", json=payload())
        replay = client.post("/v1/events/ingest", json=payload())
        changed = payload()
        changed["amount"] = 130.00
        conflict = client.post("/v1/events/ingest", json=changed)
    assert first.status_code == 201 and first.json()["replayed"] is False
    assert replay.status_code == 201 and replay.json()["replayed"] is True
    assert conflict.status_code == 409


def test_event_history_and_operations_summary(tmp_path, monkeypatch):
    with client_with_model(tmp_path, monkeypatch) as client:
        client.post("/v1/events/ingest", json=payload())
        events = client.get("/v1/events?limit=10")
        summary = client.get("/v1/operations/summary")
        one = client.get("/v1/events/pay_demo_001")
    assert events.status_code == 200 and events.json()["count"] == 1
    assert summary.json()["stored_events"] == 1
    assert one.json()["payment_id"] == "pay_demo_001"


def test_batch_scoring_and_metrics(tmp_path, monkeypatch):
    with client_with_model(tmp_path, monkeypatch) as client:
        batch = client.post("/v1/retry/score-batch", json={"items": [payload(), {**payload(), "payment_id": "pay_2"}]})
        metrics = client.get("/v1/model/metrics")
        importance = client.get("/v1/model/feature-importance")
    assert batch.status_code == 200 and batch.json()["count"] == 2
    assert metrics.status_code == 200 and metrics.json()["rows_total"] == 1200
    assert importance.status_code == 200 and importance.json()["features"]


def test_invalid_request_is_rejected(tmp_path, monkeypatch):
    with client_with_model(tmp_path, monkeypatch) as client:
        bad = payload()
        bad["failure_code"] = "unknown_failure"
        response = client.post("/v1/retry/score", json=bad)
    assert response.status_code == 422


def test_outcome_feedback_and_performance_monitor(tmp_path, monkeypatch):
    with client_with_model(tmp_path, monkeypatch) as client:
        before = client.get("/v1/monitor/performance")
        event = client.post("/v1/events/ingest", json=payload())
        outcome = client.post("/v1/events/pay_demo_001/outcome", json={"retry_succeeded": True})
        replay = client.post("/v1/events/pay_demo_001/outcome", json={"retry_succeeded": True})
        after = client.get("/v1/monitor/performance")
    assert before.json()["status"] == "insufficient_feedback"
    assert event.status_code == 201
    assert outcome.status_code == 200 and outcome.json()["replayed"] is False
    assert replay.status_code == 200 and replay.json()["replayed"] is True
    assert after.json()["labelled_events"] == 1


def test_outcome_rejects_unknown_event(tmp_path, monkeypatch):
    with client_with_model(tmp_path, monkeypatch) as client:
        response = client.post("/v1/events/not-found/outcome", json={"retry_succeeded": False})
    assert response.status_code == 404


def test_dashboard_is_served(tmp_path, monkeypatch):
    with client_with_model(tmp_path, monkeypatch) as client:
        response = client.get("/")
    assert response.status_code == 200
    assert "PulsePay" in response.text


def test_performance_monitor_activates_after_thirty_feedback_labels(tmp_path, monkeypatch):
    with client_with_model(tmp_path, monkeypatch) as client:
        store = main._store()
        for index in range(30):
            payment_id = f"labelled-{index}"
            probability = 0.8 if index % 2 else 0.2
            label = index % 2 == 1
            store.insert_or_get(
                {"payment_id": payment_id, "index": index},
                {"retry_success_probability": probability, "decision": "manual_review"},
            )
            store.record_outcome(payment_id, label)
        response = client.get("/v1/monitor/performance")
    body = response.json()
    assert response.status_code == 200
    assert body["status"] == "measured_on_recorded_feedback"
    assert body["labelled_events"] == 30
    assert body["roc_auc"] is not None


def test_performance_monitor_returns_service_unavailable_for_invalid_stored_probability(tmp_path, monkeypatch):
    with client_with_model(tmp_path, monkeypatch) as client:
        store = main._store()
        store.insert_or_get(
            {"payment_id": "corrupt-probability"},
            {"retry_success_probability": float("nan")},
        )
        store.record_outcome("corrupt-probability", True)
        response = client.get("/v1/monitor/performance")

    assert response.status_code == 503
    assert "corrupt-probability" in response.json()["detail"]
