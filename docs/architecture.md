# Architecture and engineering decisions

## Online request flow

1. Pydantic validates event fields and rejects unknown fields.
2. The trained scikit-learn pipeline creates a retry-success probability.
3. A deterministic policy evaluates failure-code eligibility, attempt count and probability bands.
4. A diagnostic routine evaluates single-feature replacements against training-set medians/modes.
5. For `/v1/events/ingest`, SQLite stores the canonical event payload and the score under a unique `payment_id`.
6. The dashboard reads the local event ledger and summary endpoints.

## Why the model and policy are separate

The classifier estimates a synthetic outcome probability. It does not decide whether a retry is permissible. The deterministic policy blocks non-retryable failure codes and sends events that reach the attempt cap to manual review. Even `recommend_retry` is a non-executing advisory value; the application does not connect to a payment provider.

## Training protocol

- Generator creates timestamped synthetic examples.
- Data is sorted by `event_time`.
- Earlier 80% trains the pipeline; later 20% is held out.
- Numeric features are standardised.
- Categorical features use one-hot encoding with unknown-category handling.
- Model quality is reported with threshold-free (ROC-AUC, average precision) and thresholded metrics (precision, recall, F1, balanced accuracy), plus Brier score.
- Permutation importance is calculated on a subset of the chronological holdout data.

This split reduces one class of temporal leakage but does not make the data representative of real payments. The generator's outcome logic is known and synthetic.

## Idempotency

The SQLite event store uses `payment_id` as a primary key and a SHA-256 hash over canonical JSON. Identical retries return the original stored record; conflicting payload reuse is rejected. This is an educational local pattern, not a substitute for a distributed idempotency service or durable ledger.

## Streaming delivery semantics

The worker publishes a score or dead-letter message, flushes the producer, and only then commits the source offset. This provides an at-least-once pattern. Consumer restarts may replay an event, so downstream consumers must deduplicate by payment ID. A production system would require an idempotent output store, schema registry, partition strategy, retry/backoff, broker ACLs, lag monitoring and disaster-recovery design.

## Delayed outcome feedback

The optional outcome endpoint attaches an observed boolean outcome to a previously stored event. Labels are immutable: repeating the same label is idempotent and a conflicting label is rejected. The performance-monitor endpoint reports classification metrics only after at least 30 labels are present. The included feedback script uses synthetic labels from the same simulator, so it demonstrates the mechanics but does not independently validate the model.

## Explanation caveat

The local sensitivity output replaces one input feature at a time with its training baseline and measures the change in predicted score. Correlated features and unrealistic combinations can make the result misleading. It is neither SHAP nor a causal explanation and must be interpreted as a diagnostic only.
