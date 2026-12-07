# Interview discussion guide

## 60-second project explanation

PulsePay is a synthetic-data fintech engineering project that predicts whether a failed payment attempt may succeed on a permitted retry. I built a chronological ML training pipeline, a typed FastAPI inference service, a deterministic policy layer, an idempotent event ledger, single-feature sensitivity diagnostics and an optional Kafka-compatible streaming worker. The model never triggers a payment. I report evaluation results only on generated synthetic data and document that limitation clearly.

## Questions to prepare

1. Why is a chronological split preferable to a random split for event data?
2. Why use one-hot encoding for nominal categories instead of ordinal encoding?
3. What is the difference between ROC-AUC and average precision on imbalanced data?
4. Why report Brier score when the API returns probabilities?
5. Why does model probability not directly make the retry decision?
6. How does the deterministic policy block non-retryable failures?
7. How does `payment_id` idempotency work, and what happens if the same key has a different payload?
8. What does at-least-once Kafka processing mean? Why can duplicate messages still happen?
9. What does PSI measure, and what are its limitations?
10. Why is the single-feature sensitivity output not a causal explanation or SHAP value?
11. What would be required before using real payment data?
12. How would you deploy the service securely with authentication, durable storage and model monitoring?

## Be precise about claims

- Say **synthetic payment-event simulator**, not real payment-provider data.
- Say **advisory retry recommendation**, not automatic retry execution.
- Say **single-feature sensitivity diagnostic**, not SHAP.
- Say **local SQLite demo ledger**, not a production transaction ledger.
- Say **at-least-once streaming example**, not exactly-once processing.
