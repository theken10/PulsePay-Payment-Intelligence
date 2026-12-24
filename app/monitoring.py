"""Population Stability Index (PSI) utility for numeric input-drift diagnostics."""
from __future__ import annotations

import numpy as np


def population_stability_index(
    expected: list[float], actual: list[float], bins: int = 10
) -> float:
    """Calculate PSI with quantile bins from the reference sample.

    PSI is a monitoring signal, not a hypothesis test or proof of model degradation.
    """
    if isinstance(bins, (bool, np.bool_)) or not isinstance(bins, (int, np.integer)):
        raise ValueError("bins must be an integer between 2 and 30")
    if bins < 2 or bins > 30:
        raise ValueError("bins must be between 2 and 30")
    e = np.asarray(expected, dtype=float)
    a = np.asarray(actual, dtype=float)
    if e.size < 2 or a.size < 2:
        raise ValueError("expected and actual samples must each contain at least two values")
    if not np.isfinite(e).all() or not np.isfinite(a).all():
        raise ValueError("samples must contain only finite numeric values")
    quantiles = np.linspace(0, 1, bins + 1)
    edges = np.unique(np.quantile(e, quantiles))
    if len(edges) < 3:
        lo, hi = float(min(e.min(), a.min())), float(max(e.max(), a.max()))
        if lo == hi:
            return 0.0
        edges = np.linspace(lo, hi, max(3, bins + 1))
    edges[0], edges[-1] = -np.inf, np.inf
    exp_counts, _ = np.histogram(e, bins=edges)
    act_counts, _ = np.histogram(a, bins=edges)
    exp_pct = np.clip(exp_counts / exp_counts.sum(), 1e-6, None)
    act_pct = np.clip(act_counts / act_counts.sum(), 1e-6, None)
    return float(np.sum((act_pct - exp_pct) * np.log(act_pct / exp_pct)))
