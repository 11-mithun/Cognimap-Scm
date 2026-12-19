from __future__ import annotations
from functools import lru_cache
import pandas as pd
from config import ROOT

P = ROOT / "data" / "policy"


@lru_cache
def impact() -> dict:
    d = pd.read_csv(P / "impact_params.csv"); return dict(zip(d.param, d.value))


@lru_cache
def freight() -> dict:
    d = pd.read_csv(P / "freight_duty.csv"); return {(r.kind, r.key): float(r.value) for r in d.itertuples()}


@lru_cache
def carbon_factors() -> dict:
    d = pd.read_csv(P / "carbon_factors.csv")
    return {r.mode: float(r.factor_kg_per_tkm) for r in d.itertuples() if r.mode != "grid"} | {"grid_kg_per_kwh": float(d[d["mode"] == "grid"].grid_factor.iloc[0])}


@lru_cache
def modal_speeds() -> dict:
    d = pd.read_csv(P / "modal_speeds.csv"); return {r.mode: r for r in d.itertuples()}


@lru_cache
def rules() -> pd.DataFrame:
    return pd.read_csv(P / "compliance_rules.csv")
