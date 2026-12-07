import pytest

from app.persistence import DuplicateEventConflict, EventStore


def test_store_inserts_then_replays_same_event(tmp_path):
    store = EventStore(tmp_path / "events.db")
    payload = {"payment_id": "pay-1", "amount": 12.5}
    score = {"decision": "manual_review", "retry_success_probability": 0.5}
    first, replayed_first = store.insert_or_get(payload, score)
    second, replayed_second = store.insert_or_get(payload, score)
    assert replayed_first is False
    assert replayed_second is True
    assert first == second


def test_store_rejects_same_id_with_different_payload(tmp_path):
    store = EventStore(tmp_path / "events.db")
    store.insert_or_get({"payment_id": "pay-1", "amount": 12.5}, {"decision": "manual_review"})
    with pytest.raises(DuplicateEventConflict):
        store.insert_or_get({"payment_id": "pay-1", "amount": 99.0}, {"decision": "do_not_retry"})


def test_store_summary_counts_decisions(tmp_path):
    store = EventStore(tmp_path / "events.db")
    store.insert_or_get({"payment_id": "pay-1"}, {"decision": "recommend_retry", "retry_success_probability": 0.8})
    store.insert_or_get({"payment_id": "pay-2"}, {"decision": "manual_review", "retry_success_probability": 0.5})
    summary = store.summary()
    assert summary["stored_events"] == 2
    assert summary["decisions"] == {"recommend_retry": 1, "manual_review": 1}


def test_delayed_outcome_requires_existing_event_and_is_idempotent(tmp_path):
    from app.persistence import EventNotFound

    store = EventStore(tmp_path / "events.db")
    with pytest.raises(EventNotFound):
        store.record_outcome("missing", True)
    store.insert_or_get(
        {"payment_id": "pay-3", "amount": 45.0},
        {"decision": "recommend_retry", "retry_success_probability": 0.81},
    )
    first, replayed_first = store.record_outcome("pay-3", True)
    second, replayed_second = store.record_outcome("pay-3", True)
    assert first == second
    assert replayed_first is False and replayed_second is True
    assert store.labelled_predictions() == [
        {"payment_id": "pay-3", "probability": 0.81, "label": 1}
    ]


def test_delayed_outcome_rejects_conflicting_relabel(tmp_path):
    store = EventStore(tmp_path / "events.db")
    store.insert_or_get({"payment_id": "pay-4"}, {"retry_success_probability": 0.25})
    store.record_outcome("pay-4", False)
    with pytest.raises(DuplicateEventConflict):
        store.record_outcome("pay-4", True)
