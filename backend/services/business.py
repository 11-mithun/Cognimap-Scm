"""Read-side business queries shared by routers and the copilot tools."""
from __future__ import annotations
import json
import networkx as nx
import numpy as np
import pandas as pd
from ml import data as D, infer
from services.params import impact


def jl(x):
    return json.loads(x) if isinstance(x, str) else (x or {})


def records(df: pd.DataFrame) -> list[dict]:
    return json.loads(df.replace({np.nan: None}).to_json(orient="records", date_format="iso"))


def pack_summary(pid: int) -> dict:
    p = D.q("select id, name, display_name, sector, currency, size, seed, config, loaded_at from packs where id=:i", i=pid).iloc[0].to_dict()
    p["config"] = jl(p["config"]); p["loaded_at"] = str(p["loaded_at"])
    c = D.q("select (select count(*) from suppliers where pack_id=:p) suppliers, (select count(*) from parts where pack_id=:p) parts, (select count(*) from orders where pack_id=:p) orders, (select count(*) from locations where pack_id=:p and type!='cluster') locations", p=pid).iloc[0].to_dict()
    return {**p, "counts": {k: int(v) for k, v in c.items()}, "notice": "Synthetic data modelled on public information. Independent personal project; not affiliated with or endorsed by any company named."}


def nodes(pid: int, types: list[str] | None = None) -> list[dict]:
    where = "l.pack_id=:p and l.type != 'cluster'" + (" and l.type in (" + ",".join(f"'{t}'" for t in types) + ")" if types else "")
    df = D.q(f"""select l.id, l.code, l.type, l.name, l.city, l.state, coalesce(l.refined_lat,l.lat) lat, coalesce(l.refined_lon,l.lon) lon, l.needs_review, l.confidence, l.precision, l.capacity, l.editable,
                        s.id supplier_id, s.tier, s.category, r.score risk, r.expected_loss_inr el, r.confidence rconf
                 from locations l left join suppliers s on s.location_id=l.id and s.pack_id=l.pack_id
                 left join risk_scores r on r.entity_type='location' and r.entity_id=l.id and r.risk_type='composite' and r.pack_id=l.pack_id where {where}""", p=pid)
    return records(df)


def node_panel(pid: int, loc_id: int) -> dict:
    l = D.q("select * from locations where pack_id=:p and id=:i", p=pid, i=loc_id)
    if l.empty: return {}
    l = l.iloc[0].to_dict(); out = {"location": {k: (None if pd.isna(v) else v) for k, v in l.items() if k not in ("source_metadata",)}, "supplier": None, "risk": [], "orders": {}, "alternates": [], "inventory": None}
    out["location"]["source_metadata"] = jl(l.get("source_metadata"))
    s = D.q("select * from suppliers where pack_id=:p and location_id=:i", p=pid, i=loc_id)
    if len(s):
        sid = int(s.id[0]); sr = s.iloc[0].to_dict()
        perf = D.q("""select count(*) n, avg(case when delay_days<=:t then 1.0 else 0 end) otif, avg(delay_days) avg_delay, avg(reject_pct) reject, sum(qty*unit_price) spend from orders where pack_id=:p and supplier_id=:s and received_at is not null""", p=pid, s=sid, t=impact()["late_threshold_days"]).iloc[0].to_dict()
        trend = D.q("select substr(ordered_at,1,7) m, avg(delay_days) d, avg(reject_pct) r from orders where pack_id=:p and supplier_id=:s and received_at is not null group by 1 order by 1", p=pid, s=sid)
        parts = D.q("select p.id, p.sku, p.name, sp.price, sp.lead_time_days, sp.is_primary from supplier_parts sp join parts p on p.id=sp.part_id where sp.pack_id=:p and sp.supplier_id=:s limit 25", p=pid, s=sid)
        out["supplier"] = {"id": sid, "name": sr["name"], "tier": int(sr["tier"]), "category": sr["category"], "certs": jl(sr["certs"]), "financial_proxy": sr["financial_proxy"], "indigenous_pct": sr["indigenous_pct"], "broker_flag": bool(sr["broker_flag"]),
                           "performance": {k: (None if pd.isna(v) else float(v)) for k, v in perf.items()}, "trend": records(trend), "parts": records(parts)}
        rs = D.q("select risk_type, score, confidence, expected_loss_inr, drivers, model_version from risk_scores where pack_id=:p and entity_type='supplier' and entity_id=:s", p=pid, s=sid)
        out["risk"] = [{**r, "drivers": jl(r["drivers"]) if r["drivers"] else []} for r in records(rs)]
        if len(parts): out["alternates"] = infer.rank_alternates(pid, int(parts.id[0]), top=3)
    else:
        rs = D.q("select risk_type, score, confidence, expected_loss_inr, drivers from risk_scores where pack_id=:p and entity_type='location' and entity_id=:s", p=pid, s=loc_id)
        out["risk"] = [{**r, "drivers": jl(r["drivers"]) if r["drivers"] else []} for r in records(rs)]
    o = D.q("select status, count(*) n from orders where pack_id=:p and (plant_id=:i or supplier_id in (select id from suppliers where location_id=:i)) group by status", p=pid, i=loc_id)
    out["orders"] = {r.status: int(r.n) for r in o.itertuples()}
    if l["type"] in ("plant", "warehouse", "dark_wh", "office", "data_centre"):
        inv = D.q("select count(distinct part_id) skus, sum(case when txn_type='receipt' then qty else 0 end) receipts from inventory_ledger where pack_id=:p and location_id=:i", p=pid, i=loc_id)
        out["inventory"] = {k: (None if pd.isna(v) else float(v)) for k, v in inv.iloc[0].to_dict().items()}
    return out


def vendor_scorecards(pid: int, top=200) -> list[dict]:
    t = impact()["late_threshold_days"]
    df = D.q("""select s.id supplier_id, s.name, s.tier, s.category, count(o.id) orders, avg(case when o.delay_days<=:t then 1.0 else 0 end) otif, avg(o.delay_days) avg_delay, avg(o.reject_pct) reject_pct, sum(o.qty*o.unit_price) spend
                from suppliers s left join orders o on o.supplier_id=s.id and o.received_at is not null where s.pack_id=:p and s.tier=1 group by s.id order by spend desc limit :n""", p=pid, t=t, n=top)
    r = D.q("select entity_id supplier_id, risk_type, score from risk_scores where pack_id=:p and entity_type='supplier'", p=pid).pivot_table(index="supplier_id", columns="risk_type", values="score").reset_index()
    return records(df.merge(r, on="supplier_id", how="left"))


def spend(pid: int, by="category") -> list[dict]:
    col = {"category": "p.category", "supplier": "s.name", "month": "substr(o.ordered_at,1,7)", "plant": "l.name"}[by]
    return records(D.q(f"""select {col} k, sum(o.qty*o.unit_price) spend, count(*) orders from orders o join parts p on p.id=o.part_id join suppliers s on s.id=o.supplier_id join locations l on l.id=o.plant_id where o.pack_id=:p group by 1 order by spend desc limit 60""", p=pid))


def part_search(pid: int, q: str = "", limit=30) -> list[dict]:
    return records(D.q("select id, sku, name, category, criticality, (select count(*) > 0 from supplier_parts sp join price_history ph on ph.supplier_part_id=sp.id where sp.part_id=parts.id and sp.pack_id=parts.pack_id) has_price_history from parts where pack_id=:p and (name like :q or sku like :q) and make_buy='buy' order by has_price_history desc, criticality desc limit :n", p=pid, q=f"%{q}%", n=limit))


def price_forecast(pid: int, part_id: int) -> dict:
    from ml import registry as R
    m = R.load(pid, "price")
    if not m: return {"error": "price model unavailable"}
    art, v, mt = m
    f = D.price_frame(pid)
    spids = D.q("select id from supplier_parts where pack_id=:p and part_id=:i", p=pid, i=part_id).id.tolist()
    g = f[f.supplier_part_id.isin(spids)]
    if g.empty: return {"error": "no price history for this part (only tracked parts have weekly history)"}
    g = g.dropna(subset=["p_ret13"]).copy()
    F = art["features"]; adj = art["adj"]
    g["p10"] = art["q"][.1].predict(g[F]) - adj; g["p50"] = art["q"][.5].predict(g[F]); g["p90"] = art["q"][.9].predict(g[F]) + adj
    last = g.sort_values("date").groupby("supplier_part_id").tail(1)
    hist = g.sort_values("date").tail(60)
    hist = hist.assign(pred_price=hist.price * (1 + hist.p50), realised_price=hist.price * (1 + hist.target))
    return {"horizon_weeks": 4, "latest": records(last[["supplier_part_id", "date", "price", "p10", "p50", "p90"]]), "history": records(hist[["supplier_part_id", "date", "price", "p10", "p50", "p90", "target"]]), "model_version": v, "coverage_80_test": mt.get("coverage_80")}


# ---------- compliance & traceability
def compliance_matrix(pid: int, scheme: str | None = None) -> dict:
    cfg = jl(D.q("select config from packs where id=:i", i=pid).config[0]); schemes = [scheme] if scheme else cfg.get("policy_refs", [])
    rules = D.q("select scheme, clause, metric, threshold, source_doc, version, as_of, needs_review, is_default from compliance_rules where pack_id=:p or pack_id is null", p=pid)
    rules = rules[rules.scheme.isin(schemes)]
    rules_all = rules
    rules = rules[rules.is_default.astype(bool)]   # matrix uses each scheme's default clause; all clauses are listed under "rules"
    o = D.q("select part_id, supplier_id, sum(qty*unit_price) v from orders where pack_id=:p and ordered_at >= date((select max(ordered_at) from orders where pack_id=:p), '-365 day') group by part_id, supplier_id", p=pid)
    cd = D.q("select part_id, supplier_id, domestic_value_pct, evidence from content_declarations where pack_id=:p", p=pid)
    m = o.merge(cd, on=["part_id", "supplier_id"], how="left")
    m["w"] = m.v / m.groupby("part_id").v.transform("sum")
    pt = m.assign(x=m.domestic_value_pct.fillna(0) * m.w).groupby("part_id").agg(dva=("x", "sum"), spend=("v", "sum"), declared=("domestic_value_pct", lambda s: s.notna().mean())).reset_index()
    parts = D.q("select id part_id, sku, name, category, criticality from parts where pack_id=:p", p=pid)
    pt = pt.merge(parts, on="part_id")
    out = []
    for r in rules.itertuples():
        if r.metric not in ("domestic_value_pct", "indigenous_content_pct"): continue
        cur = pt.assign(scheme=r.scheme, clause=r.clause, threshold=r.threshold, gap=r.threshold - pt.dva, compliant=pt.dva >= r.threshold, needs_review=r.needs_review, source_doc=r.source_doc)
        out.append(cur)
    mat = pd.concat(out) if out else pd.DataFrame()
    summ = []
    if len(mat):
        for (sc, cl), g in mat.groupby(["scheme", "clause"]):
            summ.append({"scheme": sc, "clause": cl, "threshold": float(g.threshold.iloc[0]), "parts": int(len(g)), "compliant_parts": int(g.compliant.sum()), "spend_weighted_dva": float((g.dva * g.spend).sum() / max(g.spend.sum(), 1)),
                         "needs_review": bool(g.needs_review.iloc[0]), "source_doc": g.source_doc.iloc[0]})
    return {"summary": summ, "rows": records(mat.sort_values("gap", ascending=False).head(300)) if len(mat) else [], "rules": records(rules_all)}


def closing_moves(pid: int, part_id: int, scheme: str) -> dict:
    from optimiser import sourcing as S
    thr = S.rule(pid, scheme, "domestic_value_pct", None) or S.rule(pid, scheme, "indigenous_content_pct", None)
    if thr is None: return {"error": "no threshold for scheme"}
    base = D.q("select sum(qty) q from orders where pack_id=:p and part_id=:i and ordered_at >= date((select max(ordered_at) from orders where pack_id=:p), '-90 day')", p=pid, i=part_id).q[0]
    demand = float(base or 100)
    free = S.optimise_part(pid, part_id, demand, scheme=None, min_sources=1)
    forced = S.optimise_part(pid, part_id, demand, scheme=scheme, min_sources=1)
    return {"threshold": thr, "unconstrained": free, "constrained": forced, "cost_of_compliance": None if forced["status"] != "optimal" or free["status"] != "optimal" else forced["total_landed_cost"] - free["total_landed_cost"]}


def traceability(pid: int, part_id: int) -> dict:
    links = D.q("select from_supplier_id a, to_supplier_id b, share_pct from supplier_links where pack_id=:p", p=pid)
    G = nx.DiGraph(); [G.add_edge(int(r.a), int(r.b), share=r.share_pct) for r in links.itertuples()]
    t1 = D.q("select supplier_id from supplier_parts where pack_id=:p and part_id=:i", p=pid, i=part_id).supplier_id.astype(int).tolist()
    sup = D.q("select s.id, s.name, s.tier, s.broker_flag, s.category, l.name loc_name, coalesce(l.refined_lat,l.lat) lat, coalesce(l.refined_lon,l.lon) lon from suppliers s left join locations l on l.id=s.location_id where s.pack_id=:p", p=pid).set_index("id")
    cf = D.q("select entity_id, score from risk_scores where pack_id=:p and entity_type='supplier' and risk_type='counterfeit'", p=pid).set_index("entity_id").score
    nodes_ = set(t1)
    for s in t1: nodes_ |= nx.ancestors(G, s) if s in G else set()
    nd = [{"id": int(i), "name": sup.name[i], "tier": int(sup.tier[i]), "broker": bool(sup.broker_flag[i]), "category": sup.category[i], "location": sup.loc_name[i], "lat": float(sup.lat[i]), "lon": float(sup.lon[i]), "counterfeit_p": float(cf.get(i, 0.0)), "direct": i in t1} for i in nodes_ if i in sup.index]
    ed = [{"from": int(a), "to": int(b)} for a, b in G.edges if a in nodes_ and b in nodes_]
    return {"part_id": part_id, "nodes": nd, "edges": ed, "broker_paths": sum(1 for n in nd if n["broker"]), "max_tier": max([n["tier"] for n in nd], default=0)}


def inventory_health(pid: int) -> dict:
    cases = D.q("select id, kind, entity_id, score, evidence, status, assignee, resolution, ts from anomaly_cases where pack_id=:p order by score desc", p=pid)
    parts = D.q("select id, sku, name from parts where pack_id=:p", p=pid).set_index("id")
    rows = []
    for r in cases.itertuples():
        rows.append({"id": int(r.id), "kind": r.kind, "part_id": int(r.entity_id), "sku": parts.sku.get(r.entity_id), "name": parts.name.get(r.entity_id) if r.kind != "counterfeit" else None, "score": float(r.score), "evidence": jl(r.evidence), "status": r.status, "assignee": r.assignee, "resolution": r.resolution})
    sup = D.q("select id, name from suppliers where pack_id=:p", p=pid).set_index("id").name
    for x in rows:
        if x["kind"] == "counterfeit": x["name"] = sup.get(x["part_id"]); x["sku"] = f"SUP-{x['part_id']}"
    return {"cases": rows, "counts": cases.groupby("kind").size().to_dict() if len(cases) else {}}
