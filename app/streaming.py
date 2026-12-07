"""Optional Kafka-compatible event transport (Redpanda works as the broker)."""
from __future__ import annotations

import json
import os
from typing import Any


def build_producer():
    try:
        from confluent_kafka import Producer
    except ImportError as exc:  # pragma: no cover - depends on optional broker extra
        raise RuntimeError("Install the streaming extra: pip install -r requirements-streaming.txt") from exc
    return Producer({"bootstrap.servers": os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")})


def publish_json(producer, topic: str, payload: dict[str, Any], key: str | None = None) -> None:
    producer.produce(topic, key=key, value=json.dumps(payload, separators=(",", ":")))
    producer.poll(0)


def build_consumer(group_id: str):
    try:
        from confluent_kafka import Consumer
    except ImportError as exc:  # pragma: no cover - depends on optional broker extra
        raise RuntimeError("Install the streaming extra: pip install -r requirements-streaming.txt") from exc
    return Consumer({
        "bootstrap.servers": os.getenv("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092"),
        "group.id": group_id,
        "auto.offset.reset": "earliest",
        "enable.auto.commit": False,
    })
