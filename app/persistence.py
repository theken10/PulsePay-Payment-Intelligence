"""Small SQLite event ledger for demo idempotency and operational history.

This is a local educational store, not a production payment ledger. It stores
synthetic event features and advisory model outputs only.
"""
from __future__ import annotations

import hashlib
import json
import math
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class DuplicateEventConflict(ValueError):
    """Raised when an existing event id is reused with different contents."""


class EventNotFound(ValueError):
    """Raised when delayed outcome feedback references an unknown event."""


class InvalidStoredPrediction(ValueError):
    """Raised when a labelled event contains an invalid stored probability."""


class EventStore:
    def __init__(self, path: str | Path = "data/pulsepay.db") -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._initialise()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout = 10000")
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _initialise(self) -> None:
        with self._connect() as conn:
            conn.execute("PRAGMA journal_mode = WAL")
            conn.execute(
                """CREATE TABLE IF NOT EXISTS payment_events (
                    payment_id TEXT PRIMARY KEY,
                    payload_hash TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    score_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )"""
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_payment_events_created_at "
                "ON payment_events(created_at DESC)"
            )
            conn.execute(
                """CREATE TABLE IF NOT EXISTS payment_outcomes (
                    payment_id TEXT PRIMARY KEY REFERENCES payment_events(payment_id),
                    retry_succeeded INTEGER NOT NULL CHECK(retry_succeeded IN (0, 1)),
                    observed_at TEXT NOT NULL
                )"""
            )

    @staticmethod
    def _canonical_payload(payload: dict[str, Any]) -> tuple[str, str]:
        raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False)
        return raw, hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def insert_or_get(self, payload: dict[str, Any], score: dict[str, Any]) -> tuple[dict, bool]:
        """Insert once; replay identical IDs safely; reject key reuse with changed data.

        Returns (stored_record, replayed). The primary key is the idempotency boundary.
        """
        payload_json, payload_hash = self._canonical_payload(payload)
        payment_id = str(payload["payment_id"])
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            existing = conn.execute(
                "SELECT * FROM payment_events WHERE payment_id = ?", (payment_id,)
            ).fetchone()
            if existing:
                if existing["payload_hash"] != payload_hash:
                    raise DuplicateEventConflict(
                        "payment_id already exists with a different event payload"
                    )
                return self._row_to_dict(existing), True

            created_at = datetime.now(timezone.utc).isoformat()
            conn.execute(
                """INSERT INTO payment_events
                   (payment_id, payload_hash, payload_json, score_json, created_at)
                   VALUES (?, ?, ?, ?, ?)""",
                (payment_id, payload_hash, payload_json,
                 json.dumps(score, sort_keys=True, separators=(",", ":")), created_at),
            )
            row = conn.execute(
                "SELECT * FROM payment_events WHERE payment_id = ?", (payment_id,)
            ).fetchone()
            return self._row_to_dict(row), False

    @staticmethod
    def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "payment_id": row["payment_id"],
            "event": json.loads(row["payload_json"]),
            "score": json.loads(row["score_json"]),
            "created_at": row["created_at"],
        }

    def get(self, payment_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM payment_events WHERE payment_id = ?", (payment_id,)
            ).fetchone()
        return self._row_to_dict(row) if row else None

    def list_recent(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM payment_events ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [self._row_to_dict(row) for row in rows]

    def summary(self) -> dict[str, Any]:
        records = self.list_recent(limit=10000)
        decisions: dict[str, int] = {}
        probs: list[float] = []
        for record in records:
            score = record["score"]
            decision = str(score.get("decision", "unknown"))
            decisions[decision] = decisions.get(decision, 0) + 1
            try:
                probs.append(float(score["retry_success_probability"]))
            except (KeyError, TypeError, ValueError):
                pass
        return {
            "stored_events": len(records),
            "decisions": decisions,
            "mean_retry_success_probability": round(sum(probs) / len(probs), 4) if probs else None,
            "note": "Counts are from this local demo ledger and may be synthetic.",
        }


    def record_outcome(self, payment_id: str, retry_succeeded: bool) -> tuple[dict, bool]:
        """Record delayed observed outcome once; conflicting relabels are rejected."""
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            event = conn.execute(
                "SELECT payment_id FROM payment_events WHERE payment_id = ?", (payment_id,)
            ).fetchone()
            if event is None:
                raise EventNotFound(f"No stored event exists for payment_id={payment_id}")
            existing = conn.execute(
                "SELECT * FROM payment_outcomes WHERE payment_id = ?", (payment_id,)
            ).fetchone()
            label = int(bool(retry_succeeded))
            if existing:
                if int(existing["retry_succeeded"]) != label:
                    raise DuplicateEventConflict("an observed outcome already exists with a different label")
                return {
                    "payment_id": payment_id,
                    "retry_succeeded": bool(label),
                    "observed_at": existing["observed_at"],
                }, True
            observed_at = datetime.now(timezone.utc).isoformat()
            conn.execute(
                "INSERT INTO payment_outcomes(payment_id, retry_succeeded, observed_at) VALUES (?, ?, ?)",
                (payment_id, label, observed_at),
            )
            return {
                "payment_id": payment_id,
                "retry_succeeded": bool(label),
                "observed_at": observed_at,
            }, False

    def labelled_predictions(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """SELECT e.payment_id, e.score_json, o.retry_succeeded
                   FROM payment_events e JOIN payment_outcomes o USING(payment_id)
                   ORDER BY o.observed_at ASC"""
            ).fetchall()
        result = []
        for row in rows:
            score = json.loads(row["score_json"])
            payment_id = row["payment_id"]
            try:
                raw_probability = score["retry_success_probability"]
                if isinstance(raw_probability, bool):
                    raise TypeError("boolean is not a probability")
                probability = float(raw_probability)
            except (KeyError, TypeError, ValueError) as exc:
                raise InvalidStoredPrediction(
                    f"Stored prediction for payment_id={payment_id} has no valid probability"
                ) from exc
            if not math.isfinite(probability) or not 0.0 <= probability <= 1.0:
                raise InvalidStoredPrediction(
                    f"Stored prediction for payment_id={payment_id} must be finite and within [0, 1]"
                )
            result.append({
                "payment_id": payment_id,
                "probability": probability,
                "label": int(row["retry_succeeded"]),
            })
        return result
