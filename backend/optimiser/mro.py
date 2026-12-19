"""MRO spares balancer: newsvendor (Poisson) target stock per depot with service level from criticality, then transfer-vs-buy per shortfall."""
from __future__ import annotations
import numpy as np
import pandas as pd
from scipy.stats import poisson
from ml import data as D, infer
from simulator.common import haversine_km
from services import carbon as C
from services.params import freight, impact


def balance(pid: int) -> dict:
    ip, fr = impact(), freight()
    rul = infer.rul(pid)
    assets = D.q("select id, location_id from mro_assets where pack_id=:p", p=pid)
    rul = rul.merge(assets, left_on="asset_id", right_on="id") if len(rul) else rul
    depots = D.q("select id, lat, lon, name from locations where pack_id=:p and type='mro_depot'", p=pid)
    sites = D.q("select id, lat, lon from locations where pack_id=:p", p=pid).set_index("id")
    stock = D.q("select id, part_id, depot_id, qty, min_qty, criticality, lead_time_days, unit_cost from mro_stock where pack_id=:p", p=pid)
    if depots.empty or stock.empty or rul.empty:
        return {"rows": [], "transfers": [], "summary": {}}
    # asset failure rate (per day) allocated to the nearest depot, spread over that depot's spare lines by criticality weight (assets->parts mapping is not in the pack)
    rate = {}
    for r in rul.itertuples():
        lat, lon = sites.loc[r.location_id].lat, sites.loc[r.location_id].lon
        d = haversine_km(lat, lon, depots.lat.to_numpy(), depots.lon.to_numpy()); k = int(depots.id.to_numpy()[int(np.argmin(d))])
        rate[k] = rate.get(k, 0.0) + r.p_fail90 / 90.0
    rows = []
    for dep, g in stock.groupby("depot_id"):
        w = g.criticality / g.criticality.sum()
        for r, wi in zip(g.itertuples(), w):
            lam = rate.get(dep, 0.0) * wi * r.lead_time_days * 10  # spares consumed per failure ~ 10 lines share (scaled by weight)
            sl = ip["service_level_min"] + (ip["service_level_max"] - ip["service_level_min"]) * r.criticality
            target = int(poisson.ppf(sl, max(lam, 1e-6)))
            rows.append({"depot_id": int(dep), "part_id": int(r.part_id), "qty": float(r.qty), "target": max(target, int(r.min_qty)), "service_level": sl, "lead_time_days": r.lead_time_days, "unit_cost": r.unit_cost, "lambda_lt": lam})
    df = pd.DataFrame(rows); df["gap"] = df.target - df.qty
    dep = depots.set_index("id")
    transfers = []
    for r in df[df.gap > 0].itertuples():
        surplus = df[(df.part_id == r.part_id) & (df.depot_id != r.depot_id) & (df.gap < 0)]
        best = None
        for s in surplus.itertuples():
            km = float(haversine_km(dep.lat[r.depot_id], dep.lon[r.depot_id], dep.lat[s.depot_id], dep.lon[s.depot_id])) * 1.28
            if km > ip["transfer_radius_km"]: continue
            n = min(r.gap, -s.gap)
            cost = km * fr[("unit_weight_t", "default")] * n * fr[("freight_inr_per_tkm", "road")]
            if best is None or cost < best["cost"]: best = {"from": int(s.depot_id), "qty": float(n), "cost": cost, "km": km, "co2e_kg": C.lot_carbon(km, "road", n)["co2e_kg"]}
        buy = r.gap * r.unit_cost * (1 + ip["expedite_premium_pct"])
        if best and best["cost"] < buy:
            transfers.append({"part_id": int(r.part_id), "to": int(r.depot_id), "action": "transfer", **best, "alternative_buy_cost": buy})
        else:
            transfers.append({"part_id": int(r.part_id), "to": int(r.depot_id), "action": "buy", "qty": float(r.gap), "cost": buy, "co2e_kg": 0.0, "from": None})
    return {"rows": df.to_dict("records"), "transfers": transfers, "summary": {"lines": len(df), "short_lines": int((df.gap > 0).sum()), "surplus_lines": int((df.gap < 0).sum()), "actions_cost": float(sum(t["cost"] for t in transfers))}}
