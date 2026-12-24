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


@pytest.mark.parametrize("bins", [2.5, 2.0, True, False, np.float64(3.0)])
def test_non_integer_bin_counts_are_rejected(bins):
    with pytest.raises(ValueError, match="bins must be an integer"):
        population_stability_index([1, 2, 3], [1, 2, 3], bins=bins)


def test_numpy_integer_bin_count_is_accepted():
    data = [float(x) for x in range(100)]
    assert population_stability_index(data, data, bins=np.int64(5)) < 1e-8


def test_non_finite_values_are_rejected():
    with pytest.raises(ValueError):
        population_stability_index([1, 2], [1, float("nan")])
