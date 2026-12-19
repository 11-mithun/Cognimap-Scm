"""Sourcing optimiser: MILP (PuLP/CBC) minimising landed cost + expected delay cost + risk penalty + carbon under capacity, MOQ, lead time,
single-source cap, PLI localisation and indigenous-content thresholds read from compliance_rules. Every solution is re-verified."""
from __future__ import annotations
import json
from dataclasses import dataclass, field
import numpy as np
import pandas as pd
from ml import data as D, infer
from services import carbon as C
from services.params import freight, impact, carbon_factors

TOL = 1e-6


@dataclass
class Candidate:
    supplier_id: int; name: str; price: float; unit_landed: float; moq: float; cap: float; lead: float; localised: float; indigenous: float
    importer: bool; delay_days: float; p_late: float; fail_p: float; risk_unit: float; carbon_unit: float; freight_unit: float; duty_unit: float; delay_unit: float; lane_mode: str = "road"; dist_km: float = 0.0; failure_known: bool = True


def rule(pid: int, scheme: str, metric: str, default=None):
    r = D.q("select threshold from compliance_rules where (pack_id=:p or pack_id is null) and scheme=:s and metric=:m order by is_default desc, threshold asc limit 1", p=pid, s=scheme, m=metric)
    return float(r.threshold[0]) if len(r) else default


def candidates(pid: int, part_id: int, qty: float, price_mult: dict | None = None, exclude: set | None = None, exclude_port_loc: int | None = None) -> list[Candidate]:
    ip, fr = impact(), freight()
    q = D.q("""select sp.supplier_id, s.name, sp.price, sp.moq, sp.capacity_per_month cap, sp.lead_time_days lead, sp.localised_pct, s.indigenous_pct, l.distance_km, l.mode, s.location_id, l.origin_loc_id,
                      json_extract(s.source_metadata,'$.import') imp, p.criticality, p.unit_cost
               from supplier_parts sp join suppliers s on s.id=sp.supplier_id join parts p on p.id=sp.part_id left join lanes l on l.id=sp.lane_id where sp.pack_id=:p and sp.part_id=:i""", p=pid, i=part_id)
    fp = infer.fail_prob(pid); out = []
    for r in q.itertuples():
        if exclude and r.supplier_id in exclude: continue
        if exclude_port_loc and (r.origin_loc_id == exclude_port_loc or r.location_id == exclude_port_loc): continue
        price = float(r.price) * (price_mult or {}).get("*", 1.0) * (price_mult or {}).get(int(r.supplier_id), 1.0)
        d = infer.delay_for(pid, int(r.supplier_id), part_id, qty)
        dd, pl = d["pred_days"] or 0.0, d["p_late"] or 0.0
        dist = float(r.distance_km) if pd.notna(r.distance_km) else 300.0; mode = r.mode if isinstance(r.mode, str) else "road"
        w = fr[("unit_weight_t", "default")]
        freight_u = dist * w * fr[("freight_inr_per_tkm", mode)]
        duty_u = price * fr[("duty_pct", "import")] / 100 if r.imp else 0.0
        delay_u = dd * ip["delay_cost_pct_per_day"] * price * (1 + ip["criticality_multiplier"] * r.criticality)
        fail = fp.get(int(r.supplier_id), 0.02)
        risk_u = fail * ip["failure_loss_pct_of_spend"] * price
        carb = C.lot_carbon(dist, mode, 1.0)["cost_inr"]
        out.append(Candidate(int(r.supplier_id), r.name, price, price + freight_u + duty_u + delay_u + risk_u + carb, float(r.moq), float(r.cap), float(r.lead), float(r.localised_pct), float(r.indigenous_pct), bool(r.imp), dd, pl, fail, risk_u, carb, freight_u, duty_u, delay_u, mode, dist, int(r.supplier_id) in fp))
    return out


def solve(cands: list[Candidate], demand: float, *, min_sources=1, max_lead=None, single_cap=None, loc_min=None, ind_min=None, max_failure=None, carbon_weight=1.0) -> dict:
    # Candidate localisation is stored as percentage points (0–100); loc_min/ind_min are fractions.
    c = [x for x in cands if (max_lead is None or x.lead <= max_lead) and x.cap > 0 and x.moq <= x.cap and (max_failure is None or (x.failure_known and x.fail_p <= max_failure))]
    if not c:
        return {"status": "infeasible", "reason": "no candidate satisfies lead-time/capacity filters", "allocation": []}
    if len(c) < min_sources:
        return {"status": "infeasible", "reason": "not enough eligible suppliers for the requested minimum", "allocation": []}
    tot_cap = sum(s.cap for s in c)
    if tot_cap < demand - 1e-9:
        return {"status": "infeasible", "reason": f"total supplier capacity {tot_cap:,.0f} is below demand {demand:,.0f}", "allocation": []}
    from scipy.optimize import Bounds, LinearConstraint, milp
    n = len(c)
    cost = np.concatenate([[s.unit_landed + (carbon_weight - 1) * s.carbon_unit for s in c], np.zeros(n)])
    A, lb, ub = [], [], []
    def con(row, lo, hi): A.append(row); lb.append(lo); ub.append(hi)
    con(np.concatenate([np.ones(n), np.zeros(n)]), demand, demand)
    for i, s in enumerate(c):
        r = np.zeros(2 * n); r[i], r[n + i] = 1, -s.cap; con(r, -np.inf, 0)
        r = np.zeros(2 * n); r[i], r[n + i] = 1, -max(s.moq, min(1.0, demand)); con(r, 0, np.inf)
    if min_sources > 1: con(np.concatenate([np.zeros(n), np.ones(n)]), min_sources, np.inf)
    if loc_min is not None: con(np.concatenate([[s.localised for s in c], np.zeros(n)]), loc_min * 100 * demand, np.inf)
    if ind_min is not None: con(np.concatenate([[s.indigenous for s in c], np.zeros(n)]), ind_min * 100 * demand, np.inf)
    xub = np.array([min(s.cap, single_cap * demand) if single_cap else s.cap for s in c])
    r_ = milp(cost, constraints=LinearConstraint(np.array(A), lb, ub), integrality=np.concatenate([np.zeros(n), np.ones(n)]), bounds=Bounds(np.zeros(2 * n), np.concatenate([xub, np.ones(n)])), options={"time_limit": 10})
    if not r_.success:
        return {"status": "infeasible", "reason": "constraints cannot all be met (e.g. localisation threshold vs available suppliers/capacity)", "allocation": []}
    xv = {s.supplier_id: float(r_.x[i]) for i, s in enumerate(c)}
    class _V:
        def __init__(self, v): self.v = v
        def value(self): return self.v
    x = {k: _V(v) for k, v in xv.items()}
    alloc = [{"supplier_id": s.supplier_id, "name": s.name, "qty": round(x[s.supplier_id].value() or 0, 4), "unit_landed": s.unit_landed, "price": s.price, "localised_pct": s.localised, "indigenous_pct": s.indigenous, "lead_time_days": s.lead,
              "moq": s.moq, "capacity": s.cap} for s in c if (x[s.supplier_id].value() or 0) > TOL]
    for a in alloc: a["share"] = a["qty"] / demand
    res = {"status": "optimal", "allocation": alloc, "total_landed_cost": sum(a["qty"] * a["unit_landed"] for a in alloc)}
    res["violations"] = verify(res, c, demand, min_sources=min_sources, max_lead=max_lead, single_cap=single_cap, loc_min=loc_min, ind_min=ind_min, max_failure=max_failure)
    if res["violations"]:
        return {"status": "infeasible", "reason": "independent verification rejected allocation", "allocation": [], "violations": res["violations"]}
    return res


def verify(res: dict, cands: list[Candidate], demand: float, *, min_sources=1, max_lead=None, single_cap=None, loc_min=None, ind_min=None, max_failure=None) -> list[str]:
    """Independent re-check of every constraint on the returned solution."""
    v = []; by = {s.supplier_id: s for s in cands}; a = res["allocation"]; tot = sum(r["qty"] for r in a)
    if abs(tot - demand) > 1e-3 * max(demand, 1): v.append(f"demand not met: {tot} vs {demand}")
    for r in a:
        s = by[r["supplier_id"]]
        if r["qty"] > s.cap + 1e-4: v.append(f"capacity exceeded for {s.supplier_id}")
        if r["qty"] < max(s.moq, min(1.0, demand)) - 1e-4: v.append(f"MOQ violated for {s.supplier_id}")
        if max_failure is not None and (not s.failure_known or s.fail_p > max_failure + 1e-9): v.append(f"failure probability exceeded for {s.supplier_id}")
        if max_lead is not None and s.lead > max_lead + 1e-9: v.append(f"lead time violated for {s.supplier_id}")
        if single_cap and r["qty"] > single_cap * demand + 1e-4: v.append(f"single-source cap violated for {s.supplier_id}")
    if min_sources > 1 and len(a) < min_sources: v.append("min sources violated")
    if loc_min is not None and sum(by[r["supplier_id"]].localised * r["qty"] for r in a) < loc_min * 100 * demand - 1e-3 * demand: v.append("localisation threshold violated")
    if ind_min is not None and sum(by[r["supplier_id"]].indigenous * r["qty"] for r in a) < ind_min * 100 * demand - 1e-3 * demand: v.append("indigenous-content threshold violated")
    return v


def optimise_part(pid: int, part_id: int, demand: float, scheme: str | None = None, min_sources: int = 2, max_lead: float | None = None, loc_min: float | None = None, ind_min: float | None = None,
                  price_mult=None, exclude=None, exclude_port_loc=None, max_failure=None, carbon_weight=1.0) -> dict:
    single_cap = (rule(pid, "SOURCING", "single_source_cap_pct", 70.0) or 70.0) / 100
    if scheme and loc_min is None:
        loc_min = rule(pid, scheme, "domestic_value_pct")
        if loc_min is None: loc_min = rule(pid, scheme, "indigenous_content_pct")
    cands = candidates(pid, part_id, demand, price_mult, exclude, exclude_port_loc)
    if not cands:
        return {"status": "infeasible", "reason": "no quoted suppliers for part", "allocation": []}
    ms = min_sources
    res = solve(cands, demand, min_sources=ms, max_lead=max_lead, single_cap=single_cap if ms > 1 else None, loc_min=None if loc_min is None else loc_min / 100, ind_min=None if ind_min is None else ind_min / 100, max_failure=max_failure, carbon_weight=carbon_weight)
    primary = D.q("select supplier_id from supplier_parts where pack_id=:p and part_id=:i order by is_primary desc, id limit 1", p=pid, i=part_id).supplier_id[0]
    base = next((c for c in cands if c.supplier_id == primary), cands[0])
    res["baseline"] = {"supplier_id": base.supplier_id, "name": base.name, "total_landed_cost": base.unit_landed * demand, "unit_landed": base.unit_landed}
    if res["status"] == "optimal":
        res["delta_vs_baseline"] = res["total_landed_cost"] - res["baseline"]["total_landed_cost"]
        res["delta_pct"] = res["delta_vs_baseline"] / max(res["baseline"]["total_landed_cost"], 1) * 100
    res["constraints"] = {"min_sources": ms, "single_source_cap": single_cap if ms > 1 else None, "localisation_min_pct": loc_min, "indigenous_min_pct": ind_min, "max_lead_days": max_lead, "scheme": scheme, "max_failure_pct": None if max_failure is None else max_failure * 100, "carbon_weight": carbon_weight, "source": "compliance_rules table + request"}
    res["part_id"], res["demand"] = part_id, demand
    res["components"] = [{"supplier_id": c.supplier_id, "name": c.name, "price": c.price, "freight": c.freight_unit, "duty": c.duty_unit, "expected_delay": c.delay_unit, "risk": c.risk_unit, "carbon": c.carbon_unit, "unit_landed": c.unit_landed} for c in cands]
    return res


def lot_compare(pid: int, part_id: int, qty: float, current_supplier: int, alt_supplier: int) -> dict:
    cands = {c.supplier_id: c for c in candidates(pid, part_id, qty)}
    if current_supplier not in cands or alt_supplier not in cands:
        return {"error": "both suppliers need a quote for this part"}
    def row(c):
        return {"supplier_id": c.supplier_id, "name": c.name, "price": c.price * qty, "freight": c.freight_unit * qty, "duty": c.duty_unit * qty, "expected_delay_cost": c.delay_unit * qty, "risk_penalty": c.risk_unit * qty,
                "carbon_cost": c.carbon_unit * qty, "total": c.unit_landed * qty, "predicted_delay_days": c.delay_days, "p_late": c.p_late, "co2e_kg": C.lot_carbon(c.dist_km, c.lane_mode, qty)["co2e_kg"]}
    a, b = row(cands[current_supplier]), row(cands[alt_supplier])
    return {"qty": qty, "current": a, "alternate": b, "delta_inr": b["total"] - a["total"], "delta_pct": (b["total"] - a["total"]) / max(a["total"], 1) * 100,
            "waterfall": [{"component": k, "delta": b[k] - a[k]} for k in ("price", "freight", "duty", "expected_delay_cost", "risk_penalty", "carbon_cost")]}


def elasticities(pid: int) -> dict:
    """Learned price elasticity to commodity moves: OLS slope of 4-week price return on 4-week commodity return, per commodity (from data)."""
    f = D.price_frame(pid).dropna(subset=["p_ret4", "c_ret4"])
    pk = D.q("select sp.id spid, p.commodity_key k from supplier_parts sp join parts p on p.id=sp.part_id where sp.pack_id=:p", p=pid).set_index("spid").k
    f["k"] = f.supplier_part_id.map(pk)
    out = {}
    for k, g in f.groupby("k"):
        v = g.c_ret4.var()
        if v > 0: out[k] = float(np.clip(np.cov(g.c_ret4, g.p_ret4)[0, 1] / v, -0.2, 1.5))
    return out


def scenario(pid: int, shocks: dict, top_n: int = 15) -> dict:
    """shocks: {close_port: location_id, commodity: {"steel": 0.15}, lose_supplier: id}. Re-optimises top parts by spend and returns delta vs no-shock baseline."""
    asof = D.pack_asof(pid)
    spend = D.q("select part_id, sum(qty) q, sum(qty*unit_price) v from orders where pack_id=:p and ordered_at >= :t group by part_id order by v desc limit :n", p=pid, t=str((asof - pd.Timedelta(days=90)).date()), n=top_n)
    el = elasticities(pid) if shocks.get("commodity") else {}
    pk = D.q("select id, commodity_key k, name from parts where pack_id=:p", p=pid).set_index("id")
    rows, tb, ts = [], 0.0, 0.0
    for r in spend.itertuples():
        demand = float(r.q); base = optimise_part(pid, int(r.part_id), demand, min_sources=1)
        pm = {}
        k = pk.k.get(int(r.part_id))
        if k in shocks.get("commodity", {}): pm = {"*": 1 + el.get(k, 0.5) * shocks["commodity"][k]}
        ex = {int(shocks["lose_supplier"])} if shocks.get("lose_supplier") else None
        sh = optimise_part(pid, int(r.part_id), demand, min_sources=1, price_mult=pm, exclude=ex, exclude_port_loc=shocks.get("close_port"))
        b = base.get("total_landed_cost"); s_ = sh.get("total_landed_cost")
        rows.append({"part_id": int(r.part_id), "name": pk.name.get(int(r.part_id)), "baseline": b, "shocked": s_, "delta": None if (b is None or s_ is None) else s_ - b, "status": sh["status"], "reallocated_to": [a["name"] for a in sh.get("allocation", [])]})
        if b is not None and s_ is not None: tb += b; ts += s_
    return {"shocks": shocks, "elasticities_learned": el, "baseline_total": tb, "shocked_total": ts, "delta_total": ts - tb, "delta_pct": (ts - tb) / max(tb, 1) * 100, "parts": rows, "infeasible_parts": sum(1 for x in rows if x["status"] != "optimal")}
