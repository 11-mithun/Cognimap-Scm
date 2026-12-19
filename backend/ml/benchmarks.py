"""Real benchmark loaders (manual download to data/benchmarks/, never committed). Degrade gracefully when files are absent."""
from __future__ import annotations
from pathlib import Path
import numpy as np
import pandas as pd
from config import get_settings

FILES = {"ai4i": "ai4i2020.csv", "dataco": "DataCoSupplyChainDataset.csv", "cmapss": "CMAPSSData", "m5": "m5-forecasting", "usaid": "SCMS_Delivery_History_Dataset.csv"}


def path(key: str) -> Path:
    return Path(get_settings().data_dir) / "benchmarks" / FILES[key]


def status() -> dict:
    return {k: {"file": v, "available": path(k).exists()} for k, v in FILES.items()}


def eval_ai4i(seed=0) -> dict:
    """Machine-failure classifier on AI4I 2020 (public benchmark): PR-AUC vs prevalence."""
    p = path("ai4i")
    if not p.exists():
        return {"available": False, "message": f"Download AI4I 2020 to {p} (UCI / Kaggle, free account) to enable real-benchmark results."}
    from lightgbm import LGBMClassifier
    from sklearn.metrics import average_precision_score, roc_auc_score
    from sklearn.model_selection import train_test_split
    d = pd.read_csv(p)
    d = d.rename(columns=lambda c: c.split(" [")[0].strip())
    X = d[["Air temperature", "Process temperature", "Rotational speed", "Torque", "Tool wear"]]; y = d["Machine failure"]
    Xt, Xv, yt, yv = train_test_split(X, y, test_size=.25, random_state=seed, stratify=y)
    m = LGBMClassifier(n_estimators=200, learning_rate=.05, num_leaves=15, verbose=-1, random_state=seed).fit(Xt, yt)
    pr = m.predict_proba(Xv)[:, 1]
    return {"available": True, "dataset": "AI4I 2020", "pr_auc": float(average_precision_score(yv, pr)), "auc": float(roc_auc_score(yv, pr)), "prevalence": float(yv.mean()), "n": int(len(d))}


def eval_dataco(seed=0) -> dict:
    p = path("dataco")
    if not p.exists():
        return {"available": False, "message": f"Download DataCo Smart Supply Chain to {p} (Kaggle, free account) to enable real-benchmark late-delivery results."}
    from lightgbm import LGBMClassifier
    from sklearn.metrics import average_precision_score
    d = pd.read_csv(p, encoding="latin-1")
    y = d["Late_delivery_risk"]
    X = d[["Days for shipment (scheduled)", "Order Item Quantity", "Sales", "Order Item Discount Rate"]].copy()
    X["mode"] = d["Shipping Mode"].astype("category").cat.codes
    n = int(len(X) * .75)
    m = LGBMClassifier(n_estimators=200, learning_rate=.05, verbose=-1, random_state=seed).fit(X.iloc[:n], y.iloc[:n])
    return {"available": True, "dataset": "DataCo", "pr_auc": float(average_precision_score(y.iloc[n:], m.predict_proba(X.iloc[n:])[:, 1])), "prevalence": float(y.iloc[n:].mean()), "n": int(len(d))}
