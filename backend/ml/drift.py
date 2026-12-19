from __future__ import annotations
import numpy as np
import pandas as pd


def psi(ref: np.ndarray, cur: np.ndarray, bins: int = 10) -> float:
    ref, cur = np.asarray(ref, float), np.asarray(cur, float)
    ref, cur = ref[~np.isnan(ref)], cur[~np.isnan(cur)]
    if len(ref) < 20 or len(cur) < 20:
        return 0.0
    edges = np.unique(np.quantile(ref, np.linspace(0, 1, bins + 1)))
    if len(edges) < 3:
        return 0.0
    a = np.histogram(np.clip(ref, edges[0], edges[-1]), edges)[0] / len(ref) + 1e-4
    b = np.histogram(np.clip(cur, edges[0], edges[-1]), edges)[0] / len(cur) + 1e-4
    return float(np.sum((b - a) * np.log(b / a)))


def drift_report(ref: pd.DataFrame, cur: pd.DataFrame, threshold: float = 0.25) -> dict:
    cols = [c for c in ref.columns if c in cur.columns]
    per = {c: psi(ref[c].to_numpy(), cur[c].to_numpy()) for c in cols}
    worst = max(per.values()) if per else 0.0
    return {"psi": per, "max_psi": worst, "retrain_suggested": worst > threshold, "threshold": threshold}
