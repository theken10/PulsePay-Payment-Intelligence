"""Publish deterministic synthetic failed-payment attempts to Redpanda/Kafka."""
from __future__ import annotations

import argparse
import time

from app.simulator import generate_failed_attempts
from app.streaming import build_producer, publish_json


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", type=int, default=100)
    parser.add_argument("--delay-ms", type=int, default=30)
    parser.add_argument("--seed", type=int, default=123)
    parser.add_argument("--topic", default="payment-attempts")
    args = parser.parse_args()
    if args.rows < 1 or args.delay_ms < 0:
        parser.error("--rows must be positive and --delay-ms must be non-negative")
    producer = build_producer()
    data = generate_failed_attempts(max(args.rows, 500), args.seed).head(args.rows)
    sent = 0
    try:
        for row in data.to_dict(orient="records"):
            payload = {
                "payment_id": f"pay_demo_{sent + 1:06d}",
                "amount": float(row["amount"]),
                "currency": row["currency"],
                "hour_utc": int(row["hour_utc"]),
                "attempt_count_24h": int(row["attempt_count_24h"]),
                "issuer_load": float(row["issuer_load"]),
                "network_latency_ms": float(row["network_latency_ms"]),
                "device_trusted": bool(row["device_trusted"]),
                "cross_border": bool(row["cross_border"]),
                "merchant_category": row["merchant_category"],
                "channel": row["channel"],
                "failure_code": row["failure_code"],
            }
            publish_json(producer, args.topic, payload, key=payload["payment_id"])
            sent += 1
            if args.delay_ms:
                time.sleep(args.delay_ms / 1000)
        remaining = producer.flush(15.0)
        if remaining:
            raise TimeoutError(f"{remaining} event(s) were not delivered")
    finally:
        producer.flush(5.0)
    print(f"Published {sent} synthetic events to {args.topic}")


if __name__ == "__main__":
    main()
