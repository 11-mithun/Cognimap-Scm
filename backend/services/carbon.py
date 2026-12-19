from __future__ import annotations
from services.params import carbon_factors, freight, impact


def lane_co2e_kg(distance_km: float, weight_t: float, mode: str) -> float:
    cf = carbon_factors()
    return float(distance_km * weight_t * cf.get(mode, cf["road"]))


def unit_weight(part_meta=None) -> float:
    return freight()[("unit_weight_t", "default")]


def lot_carbon(distance_km, mode, qty, weight_t_per_unit=None) -> dict:
    w = (weight_t_per_unit or unit_weight()) * qty
    kg = lane_co2e_kg(distance_km, w, mode)
    return {"co2e_kg": kg, "cost_inr": kg / 1000 * impact()["carbon_price_inr_per_tco2e"], "weight_t": w, "factor_kg_per_tkm": carbon_factors().get(mode), "source": "data/policy/carbon_factors.csv (versioned, verify)"}
