# PulsePay — Real-Time Payment Intelligence & Retry Prediction

PulsePay is an educational fintech engineering system that estimates whether a **failed payment attempt** may succeed on a permitted retry. It combines a reproducible ML pipeline, a FastAPI scoring service, a deterministic retry policy, model diagnostics, an idempotent event ledger, an operations dashboard, and an optional Kafka-compatible streaming path.

> **Safety and scope:** PulsePay uses generated synthetic events only. It does not connect to payment rails, initiate payments, access bank accounts, or make financial decisions. Recommendations are advisory and never execute a retry. Synthetic evaluation metrics are not evidence of real-world payment performance.

## Why this project is relevant to applied AI engineering

- **ML engineering:** chronological model training, probability scoring, classification metrics, model artifacts and versioning.
- **Data engineering:** schema-validated payment events, batch scoring and Kafka-compatible event ingestion.
- **Backend engineering:** typed FastAPI endpoints, event persistence, idempotency and operational summaries.
- **Explainability:** global permutation importance and single-feature baseline sensitivity diagnostics.
- **Responsible automation:** deterministic policy gates remain separate from model predictions; non-retryable failures are blocked and attempt caps require manual review.
- **Operations:** event history, drift checks, dead-letter routing and a lightweight dashboard.

## Architecture

```text
Synthetic event generator
        |                         Optional Kafka-compatible stream
        v                                      |
Schema validation <---------------- payment-attempts topic
        |                                      |
        v                                      v
Feature engineering                     Stream scoring worker
        |                                      |
        v                                      v
Chronological training              retry-scores / dead-letter topic
        |
        v
Scikit-learn model artifact + metrics + training baseline
        |
        v
FastAPI inference service
   |          |            |
   |          |            +--> Feature sensitivity diagnostics
   |          +--------------> Deterministic retry policy / human review
   +-------------------------> SQLite event ledger (idempotent ingestion)
                                      |
                                      v
                               Operations dashboard
```

## Main capabilities

### 1. Machine-learning pipeline

- Reproducible synthetic payment-attempt generator.
- Feature engineering for amount, currency, attempt count, issuer load, network latency, device trust, cross-border context, merchant category, channel and failure code.
- Chronological 80/20 train/test split to reduce temporal leakage.
- `HistGradientBoostingClassifier` with standardised numeric features and one-hot encoded categorical features.
- ROC-AUC, average precision, accuracy, balanced accuracy, precision, recall, F1 and Brier score.
- Global permutation importance on a chronological holdout sample.
- Model version, training metadata and training-feature baseline saved with artifacts.

### 2. Inference and explainability API

- Single and batch payment-attempt scoring.
- Probability estimate plus a separate deterministic policy decision.
- Single-feature baseline sensitivity diagnostics for the top changing features.
- Model metrics and feature-importance endpoints.
- Input validation rejects unexpected fields, unsupported currencies and invalid failure codes.

The sensitivity method changes one feature at a time to its training baseline. It is **not SHAP, causal attribution, or proof that a feature caused an outcome**.

### 3. Safe retry decision policy

| Condition | Policy outcome |
|---|---|
| Failure is not retryable (`insufficient_funds`, `invalid_card`, `suspected_fraud`) | `do_not_retry` |
| Retryable failure but 3 or more attempts in 24 hours | `manual_review` |
| Predicted probability >= 0.70 | `recommend_retry` (advisory only) |
| Predicted probability >= 0.45 and < 0.70 | `manual_review` |
| Predicted probability < 0.45 | `do_not_retry` |

These are demonstration thresholds, not bank, card-network or payment-provider rules. PulsePay has no code path that executes a retry.

### 4. Event ledger and idempotency

- SQLite stores synthetic request features and the corresponding advisory score.
- `payment_id` is the idempotency key.
- Repeating the same ID with the same payload returns the original stored result.
- Reusing an ID with a different payload returns HTTP `409 Conflict`.
- This is a local demo ledger, not a production-grade financial ledger.

### 5. Optional event streaming

The optional Redpanda/Kafka-compatible path consumes `payment-attempts`, validates and scores each event, and publishes advisory results to `retry-scores`. Invalid/poison events are sent to `payment-attempts-dlq`. Consumer offsets are committed after the output record is flushed, giving an at-least-once processing pattern; duplicates remain possible and downstream consumers should be idempotent.

## Quick start

Python 3.11+ is recommended.

```bash
python -m venv .venv
# Windows PowerShell: .venv\\Scripts\\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python -m scripts.train_model --rows 30000 --seed 42
uvicorn app.main:app --reload
```

Open:

- Dashboard: <http://127.0.0.1:8000/>
- API documentation: <http://127.0.0.1:8000/docs>
- Health: <http://127.0.0.1:8000/health>

## Example API request

```bash
curl -X POST http://127.0.0.1:8000/v1/retry/score \\
  -H 'content-type: application/json' \\
  -d '{
    "payment_id": "pay_demo_001",
    "amount": 125.50,
    "currency": "EUR",
    "hour_utc": 14,
    "attempt_count_24h": 1,
    "issuer_load": 0.35,
    "network_latency_ms": 420,
    "device_trusted": true,
    "cross_border": false,
    "merchant_category": "retail",
    "channel": "card",
    "failure_code": "issuer_unavailable"
  }'
```

To score and store an event idempotently, use `POST /v1/events/ingest` with the same JSON body. Repeating the same `payment_id` and payload returns the original result; a changed payload with an existing ID returns `409`. A separate `/v1/events/{payment_id}/outcome` endpoint accepts delayed feedback for a stored event; `/v1/monitor/performance` reports metrics after at least 30 labels have been collected.

## Train and evaluate

```bash
python -m scripts.train_model --rows 30000 --seed 42
```

Artifacts are written to `models/`:

- `retry_success.joblib` — fitted preprocessing/model pipeline;
- `metrics.json` — chronological holdout metrics and dataset metadata;
- `baseline.json` — training feature medians/modes for sensitivity diagnostics;
- `feature_importance.json` — permutation importance on a synthetic holdout sample.

The generator embeds a known synthetic outcome mechanism. High scores show only that the model learned patterns in this simulator. The project must be validated on a legally usable, independently labelled dataset before making claims about real payment success or production value.

## API endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/` | Operations dashboard |
| `GET` | `/health` | Service and model status |
| `POST` | `/v1/retry/score` | Score one failed payment attempt |
| `POST` | `/v1/retry/score-batch` | Score up to 100 attempts |
| `POST` | `/v1/events/ingest` | Score and persist an event idempotently |
| `GET` | `/v1/events` | List recent event history |
| `GET` | `/v1/events/{payment_id}` | Retrieve one stored event |
| `GET` | `/v1/operations/summary` | Event and decision summary |
| `POST` | `/v1/events/{payment_id}/outcome` | Record a delayed observed outcome for a stored demo event |
| `GET` | `/v1/monitor/performance` | Evaluate predictions against recorded delayed outcomes |
| `GET` | `/v1/model/metrics` | Training metrics |
| `GET` | `/v1/model/feature-importance` | Global permutation importance |
| `POST` | `/v1/monitor/psi` | Calculate PSI between numeric samples |

## Run the streaming demo (optional)

Requires Docker Compose and the optional Kafka client dependency.

```bash
docker compose up --build
```

In a second terminal:

```bash
pip install -r requirements-streaming.txt
python -m scripts.publish_demo_events --rows 100 --delay-ms 30
```

The API dashboard is available at <http://127.0.0.1:8000/>. The broker's host port is `19092` if you want to inspect topics with an external Kafka client.

To simulate delayed outcome feedback in the local SQLite ledger (for model-monitoring practice), run:

```bash
python -m scripts.simulate_feedback --rows 500 --seed 2027
curl http://127.0.0.1:8000/v1/monitor/performance
```

This script uses the simulator's synthetic ground-truth labels; its measured metrics are not real payment performance.

## Tests

```bash
pip install -r requirements.txt
python -m scripts.train_model --rows 5000
pytest -q
```

GitHub Actions runs compilation, training and the test suite on Python 3.11.

## Limitations and responsible use

- Every event and target label is generated by a simulator; no real bank or customer data is included.
- The synthetic model's probabilities are not calibrated to real payment-provider outcomes.
- Retry policy thresholds are examples and are not operational payment rules.
- The SQLite ledger is for local demonstrations only.
- The Kafka demo provides at-least-once processing; duplicate outputs are possible.
- The API has no authentication or authorisation. Do not expose it publicly or connect real customer data.
- Production use would require trusted identity, access control, secrets management, encryption, rate limiting, audit controls, durable event storage, schema governance, model governance, legal review, operational risk approval and security testing.

See [`docs/architecture.md`](docs/architecture.md), [`docs/model-card.md`](docs/model-card.md), and [`docs/interview-notes.md`](docs/interview-notes.md) for further details.


## Additional engineering project: BankCore Ledger Engine

This repository also includes an independent Java/Spring Boot banking backend in [`bankcore/`](bankcore/). BankCore focuses on double-entry ledger postings, idempotent transfers, PostgreSQL row-level locking, concurrency-safe balance updates, reconciliation, audit records and a transactional outbox. It is documented and tested as a separate Maven application; it does not connect to real banks or payment rails.

- [BankCore documentation and quick start](bankcore/README.md)
- [BankCore Java source](bankcore/src/main/java/)
- [BankCore PostgreSQL integration tests](bankcore/src/test/)
