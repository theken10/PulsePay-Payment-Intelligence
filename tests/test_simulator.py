from app.simulator import generate_failed_attempts


def test_generator_is_reproducible_and_has_both_classes():
    first = generate_failed_attempts(1000, seed=7)
    second = generate_failed_attempts(1000, seed=7)
    assert first.equals(second)
    assert set(first["retry_succeeded"].unique()) == {0, 1}
    assert len(first) == 1000
