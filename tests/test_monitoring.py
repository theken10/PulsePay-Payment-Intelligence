import numpy as np
import pytest

from app.monitoring import population_stability_index


def test_same_distribution_has_low_psi():
    data = [float(x) for x in range(100)]
    assert population_stability_index(data, data) < 1e-8


def test_shifted_distribution_increases_psi():
    expected = [float(x) for x in range(100)]
    actual = [float(x + 80) for x in range(100)]
    assert population_stability_index(expected, actual) > 0.1


def test_small_sample_is_rejected():
    with pytest.raises(ValueError):
        population_stability_index([1], [2])


def test_invalid_bins_are_rejected():
    with pytest.raises(ValueError):
        population_stability_index([1, 2], [1, 2], bins=1)


def test_non_finite_values_are_rejected():
    with pytest.raises(ValueError):
        population_stability_index([1, 2], [1, float("nan")])


@pytest.mark.parametrize(
    ("expected", "actual"),
    [
        ([1, 1, 1], [1, 1, 1]),
        ([1, 1, 1], [2, 2, 2]),
        ([1, 1, 1], [1, 2, 3]),
    ],
    ids=["identical-constant", "different-constant", "constant-vs-mixed"],
)
def test_constant_reference_samples_produce_finite_nonnegative_psi(expected, actual):
    psi = population_stability_index(expected, actual)
    assert np.isfinite(psi)
    assert psi >= 0.0


def test_identical_constant_samples_have_zero_psi():
    assert population_stability_index([1, 1, 1], [1, 1, 1]) == 0.0
