"""Consume synthetic payment attempts and publish advisory scores or DLQ records.

Delivery is at-least-once: the source offset is committed only after the output
(or dead-letter) message has been flushed to the broker. Consumers must still
be prepared for duplicate messages.
"""
from __future__ import annotations

import json
import os
import signal

import pandas as pd

from app.modeling import MODEL_VERSION, load_model
from app.policy import decide_retry
from app.schemas import RetryScoreRequest
from app.streaming import build_consumer, build_producer, publish_json


def _flush_or_raise(producer, timeout: float = 5.0) -> None:
    remaining = producer.flush(timeout)
    if remaining:
        raise TimeoutError(f"{remaining} Kafka message(s) were not delivered within {timeout}s")


def main() -> None:
    input_topic = os.getenv("PAYMENT_INPUT_TOPIC", "payment-attempts")
    output_topic = os.getenv("PAYMENT_OUTPUT_TOPIC", "retry-scores")
    dlq_topic = os.getenv("PAYMENT_DLQ_TOPIC", "payment-attempts-dlq")
    consumer = build_consumer(os.getenv("KAFKA_GROUP_ID", "pulsepay-retry-scorer"))
    producer = build_producer()
    model = load_model(os.getenv("PULSEPAY_MODEL_PATH", "models/retry_success.joblib"))
    consumer.subscribe([input_topic])
    running = True

    def stop(*_):
        nonlocal running
        running = False

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    print(f"Consuming {input_topic}; publishing advisory scores to {output_topic}; DLQ={dlq_topic}")
    try:
        while running:
            message = consumer.poll(1.0)
            if message is None:
                continue
            if message.error():
                print(f"Kafka message error: {message.error()}")
                continue
            raw = message.value().decode("utf-8", errors="replace")
            try:
                record = json.loads(raw)
                request = RetryScoreRequest.model_validate(record)
                features = pd.DataFrame([request.model_features()])
                probability = float(model.predict_proba(features)[0, 1])
                result = {
                    "payment_id": request.payment_id,
                    "retry_success_probability": round(probability, 4),
                    **decide_retry(request.failure_code, request.attempt_count_24h, probability),
                    "model_version": MODEL_VERSION,
                    "execution_status": "not_executed",
                    "notice": "Advisory simulation only; no payment retry is initiated.",
                }
                publish_json(producer, output_topic, result, key=request.payment_id)
                _flush_or_raise(producer)
            except Exception as exc:
                # Poison events are sent to a DLQ so they do not block the partition forever.
                dead_letter = {
                    "source_topic": input_topic,
                    "source_partition": message.partition(),
                    "source_offset": message.offset(),
                    "error_type": type(exc).__name__,
                    "error_message": str(exc)[:500],
                    "raw_event": raw[:10_000],
                }
                publish_json(producer, dlq_topic, dead_letter,
                             key=str(message.key().decode("utf-8", errors="replace") if message.key() else message.offset()))
                _flush_or_raise(producer)
                print(f"Sent invalid event at partition={message.partition()} offset={message.offset()} to DLQ")
            # At-least-once: commit only after a result or DLQ record was flushed.
            consumer.commit(message=message, asynchronous=False)
    finally:
        _flush_or_raise(producer)
        consumer.close()


if __name__ == "__main__":
    main()
