"""Small, JSON-safe held-out evaluation summaries. No training or I/O."""
from __future__ import annotations
import numpy as np


def reliability(y, p, bins: int = 10) -> list[dict]:
    y, p = np.asarray(y, dtype=float), np.asarray(p, dtype=float)
    if y.ndim != 1 or p.shape != y.shape or bins < 1:
        raise ValueError("invalid reliability inputs")
    mask = np.isfinite(y) & np.isfinite(p) & (p >= 0) & (p <= 1) & ((y == 0) | (y == 1))
    y, p = y[mask], p[mask]
    out = []
    for i in range(bins):
        selected = (p >= i / bins) & ((p < (i + 1) / bins) if i < bins - 1 else (p <= 1))
        n = int(selected.sum())
        if n:
            observed = float(y[selected].mean())
            z = 1.959963984540054
            center = (observed + z*z/(2*n))/(1+z*z/n)
            half = z*np.sqrt(observed*(1-observed)/n + z*z/(4*n*n))/(1+z*z/n)
            out.append({"observed_ci_lower": float(max(0, center-half)), "observed_ci_upper": float(min(1, center+half)), "lower": i / bins, "upper": (i + 1) / bins, "count": n,
                        "mean_predicted": float(p[selected].mean()), "observed": float(y[selected].mean())})
    return out


def gain_importance(model, features) -> list[dict]:
    values = np.asarray(model.booster_.feature_importance(importance_type="gain"), dtype=float)
    total = float(values.sum())
    if total <= 0 or len(features) != len(values):
        return []
    return sorted([{"feature": str(f), "share": float(v / total)} for f, v in zip(features, values)], key=lambda r: -r["share"])[:8]
