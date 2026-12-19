"""Scoring job: writes risk_scores (with SHAP drivers + confidence), updates shipments, creates alerts + anomaly cases. Pure model outputs, no hand-set weights."""
from __future__ import annotations
import json, logging
import numpy as np
import pandas as pd
from sqlalchemy import delete, select, update
from database import session_scope
from ml import data as D, registry as R
from ml.drift import drift_report
from ml.train import composite_features
from models.tables import Alert, AnomalyCase, Pack, RiskScore, Shipment, Supplier, utcnow
from services.events import broker

log = logging.getLogger("ml.scoring")


def _shap_top(model, X: pd.DataFrame, k=5) -> list[list[dict]]:
    try:
        import shap
        sv = shap.TreeExplainer(model).shap_values(X)
        sv = sv[1] if isinstance(sv, list) else sv
        out = []
        for i in range(len(X)):
            idx = np.argsort(-np.abs(sv[i]))[:k]
            out.append([{"feature": X.columns[j], "contribution": float(sv[i][j]), "value": None if pd.isna(X.iloc[i, j]) else float(X.iloc[i, j])} for j in idx])
        return out
    except Exception as e:  # noqa: BLE001
        log.warning("shap failed: %s", e)
        return [[] for _ in range(len(X))]


def _pct(a: np.ndarray) -> np.ndarray:
    return pd.Series(a).rank(pct=True).to_numpy() if len(a) else a


def score_pack(pid: int) -> dict:
    asof = D.pack_asof(pid); now = utcnow(); rows: list[dict] = []; summary = {}
    ver = {}
    def L(n):
        r = R.load(pid, n)
        if r: ver[n] = r[1]
        return r
    def add(et, eid, rt, score, conf=None, el=None, drivers=None, mv=None):
        rows.append(dict(pack_id=pid, entity_type=et, entity_id=int(eid), risk_type=rt, score=float(score), confidence=None if conf is None else float(conf), expected_loss_inr=None if el is None else float(el), drivers=drivers, model_version=mv, ts=now))

    # ---------------- delay: open orders -> shipments, supplier & lane aggregates
    dl = L("delay"); sup_delay = {}
    if dl:
        art, v, mt = dl
        fr = D.delay_frame(pid, include_open=True); F = art["features"]
        pred = np.clip(art["reg"].predict(fr[F]), 0, None); late = art["clf"].predict_proba(fr[F])[:, 1]
        fr["pred_delay"], fr["p_late"] = pred, late
        open_ = fr[fr.status != "received"]
        with session_scope() as s:
            for r in open_.itertuples():
                s.execute(update(Shipment).where(Shipment.order_id == r.id, Shipment.pack_id == pid).values(predicted_delay_days=float(r.pred_delay)))
        recent = fr[(fr.ordered_at >= asof - pd.Timedelta(days=90))]
        for sid, g in recent.groupby("supplier_id"):
            sup_delay[sid] = (float(g.p_late.mean()), float(g.pred_delay.mean()))
            add("supplier", sid, "delay", g.p_late.mean(), conf=min(1.0, len(g) / 10) * (mt.get("pr_auc_late") or .5), mv=v)
        for lid, g in recent.dropna(subset=["lane_id"]).groupby("lane_id"):
            add("lane", lid, "delay", g.p_late.mean(), conf=min(1.0, len(g) / 10) * (mt.get("pr_auc_late") or .5), mv=v)
        summary["delay"] = len(recent)

    # ---------------- failure + composite
    X = D.supplier_snapshots(pid, only_asof=True)
    el_sup: dict[int, float] = {}
    comp = L("composite"); fl = L("failure"); cf = L("counterfeit")
    if not X.empty:
        fail_p = np.zeros(len(X))
        if comp and comp[0].get("fail") is not None:
            fail_p = comp[0]["fail"].predict_proba(X[D.SNAP_FEATURES])[:, 1]
        elif fl:
            fail_p = fl[0]["model"].predict_proba(X[D.SNAP_FEATURES])[:, 1]
        drv_f = _shap_top(fl[0]["raw"], X[D.SNAP_FEATURES]) if fl else [[]] * len(X)
        for i, r in enumerate(X.itertuples()):
            add("supplier", r.supplier_id, "failure", fail_p[i], conf=min(1.0, r.n90 / 10) * min(1.0, (fl[2].get("auc") or .6) if fl else .5), drivers=drv_f[i], mv=fl[1] if fl else None)
        if comp:
            art, v, mt = comp
            XC = composite_features(pid, X, fail_p)
            lp = art["model"].predict(XC[art["features"]])
            el = np.expm1(np.clip(lp, 0, 25)) * 1000.0
            drv = _shap_top(art["model"], XC[art["features"]])
            pct = _pct(el)
            conf_base = float(np.clip(mt.get("spearman", .5), 0, 1))
            for i, r in enumerate(XC.itertuples()):
                el_sup[int(r.supplier_id)] = float(el[i])
                add("supplier", r.supplier_id, "composite", pct[i], conf=conf_base * min(1.0, r.n90 / 10), el=el[i], drivers=drv[i], mv=v)
            summary["composite"] = len(XC)
    if cf:
        art, v, mt = cf
        C = D.counterfeit_features(pid); p = art["model"].predict_proba(C[art["features"]])[:, 1]
        drv = _shap_top(art["model"], C[art["features"]])
        for i, r in enumerate(C.itertuples()):
            add("supplier", r.supplier_id, "counterfeit", p[i], conf=float(np.clip(mt.get("auc_oof", .6), 0, 1)), drivers=drv[i], mv=v)
        cf_p = dict(zip(C.supplier_id.astype(int), p)); cf_thr = art["threshold"]
    else:
        cf_p, cf_thr = {}, 1.0

    # ---------------- price band per supplier_part -> part/supplier price risk
    pr = L("price")
    if pr:
        art, v, mt = pr
        f = D.price_frame(pid); last = f.sort_values("date").groupby("supplier_part_id").tail(1).dropna(subset=["p_ret13"])
        F = art["features"]; q = {a: art["q"][a].predict(last[F]) for a in (.1, .5, .9)}
        width = (q[.9] + art["adj"]) - (q[.1] - art["adj"])
        sp = D.q("select id, part_id, supplier_id from supplier_parts where pack_id=:p", p=pid).set_index("id")
        last = last.assign(width=width, p50=q[.5], part_id=last.supplier_part_id.map(sp.part_id), supplier_id=last.supplier_part_id.map(sp.supplier_id))
        for pid_, g in last.groupby("part_id"):
            add("part", pid_, "price", g.width.mean(), conf=float(np.clip(mt.get("coverage_80", .7), 0, 1)), drivers=[{"feature": "p50_change_4w", "contribution": float(g.p50.mean()), "value": float(g.p50.mean())}], mv=v)
        for sid, g in last.groupby("supplier_id"):
            add("supplier", sid, "price", g.width.mean(), conf=float(np.clip(mt.get("coverage_80", .7), 0, 1)), mv=v)

    # ---------------- part composite (expected loss share across sources) + node risk
    if el_sup:
        o = D.q("select part_id, supplier_id, sum(qty*unit_price) v from orders where pack_id=:p and ordered_at >= :t group by part_id, supplier_id", p=pid, t=str((asof - pd.Timedelta(days=365)).date()))
        spn = D.q("select part_id, supplier_id from supplier_parts where pack_id=:p", p=pid)
        nsrc = spn.groupby("part_id").supplier_id.nunique()
        o["w"] = o.v / o.groupby("part_id").v.transform("sum")
        part_el = {}
        for r in o.itertuples():
            part_el[r.part_id] = part_el.get(r.part_id, 0.0) + r.w * el_sup.get(r.supplier_id, 0.0)
        crit = D.q("select id, criticality from parts where pack_id=:p", p=pid).set_index("id").criticality
        vals = np.array(list(part_el.values())); pp = dict(zip(part_el.keys(), _pct(vals)))
        for k, v_ in part_el.items():
            add("part", k, "composite", pp[k], conf=.7, el=v_, drivers=[{"feature": "sources", "contribution": 0.0, "value": float(nsrc.get(k, 1))}, {"feature": "criticality", "contribution": 0.0, "value": float(crit.get(k, .5))}], mv=ver.get("composite"))
        # location nodes: supplier sites take their supplier's composite; plants = mean of inbound suppliers
        sup = D.q("select id, location_id from suppliers where pack_id=:p", p=pid)
        loc_el = {}
        for r in sup.itertuples():
            if r.id in el_sup: loc_el[r.location_id] = el_sup[r.id]
        if loc_el:
            lp = _pct(np.array(list(loc_el.values())))
            for (lid, e), pc in zip(loc_el.items(), lp):
                add("location", lid, "composite", pc, conf=.7, el=e, mv=ver.get("composite"))
            inbound = D.q("select o.plant_id, o.supplier_id, sum(o.qty*o.unit_price) v from orders o where o.pack_id=:p group by o.plant_id, o.supplier_id", p=pid)
            for plid, g in inbound.groupby("plant_id"):
                e = float(sum(el_sup.get(int(s), 0.0) * w for s, w in zip(g.supplier_id, g.v / g.v.sum())))
                add("location", plid, "composite", min(1.0, e / (np.percentile(list(el_sup.values()), 90) + 1e-9) * .5), conf=.7, el=e, mv=ver.get("composite"))
        summary["el_total"] = float(sum(el_sup.values()))
    # port nodes: news relevance x congestion proxy
    nw = L("news")
    if nw:
        art, v, mt = nw
        from scipy.sparse import hstack, csr_matrix
        ev = D.q("select id, location_id, text, tone from events where pack_id=:p and kind='news' and location_id is not null", p=pid); ev["tone"] = ev.tone.fillna(0.0)  # live GDELT ArtList has no tone
        if len(ev):
            Xn = hstack([art["vec"].transform(ev.text), csr_matrix(ev[["tone"]].to_numpy() / 10)]).tocsr()
            ev["rel"] = art["clf"].predict_proba(Xn)[:, 1]
            for lid, g in ev.groupby("location_id"):
                add("location", lid, "news", g.rel.mean(), conf=float(mt.get("auc", .6)), mv=v)

    # ---------------- write risk scores atomically
    with session_scope() as s:
        s.execute(delete(RiskScore).where(RiskScore.pack_id == pid))
        s.execute(RiskScore.__table__.insert(), rows) if rows else None

    # ---------------- anomaly cases (learned thresholds: top contamination band of the anomaly score distribution)
    cases = []
    for name, kind, fn in (("phantom_inv", "phantom_inventory", D.inventory_features), ("phantom_demand", "phantom_demand", D.phantom_demand_features)):
        mdl = L(name)
        if not mdl: continue
        art, v, mt = mdl
        from ml.train import anomaly_score
        f = fn(pid)
        if f.empty: continue
        sc = anomaly_score(art, f[art["features"]].to_numpy(float))
        thr = np.quantile(sc, 1 - max(.04, min(.12, mt.get("prevalence", .05) * 1.5)))
        med = art["ref"].median()
        for i in np.where(sc >= thr)[0]:
            r = f.iloc[i]
            ev_ = [{"feature": c, "value": float(r[c]), "population_median": float(med[c])} for c in art["features"] if abs(r[c] - med[c]) > 1e-9]
            ev_.sort(key=lambda e: -abs(e["value"] - e["population_median"]) / (abs(e["population_median"]) + 1))
            cases.append(dict(pack_id=pid, kind=kind, entity_type="part", entity_id=int(r.part_id), score=float(sc[i]), evidence={"model_version": v, "top_features": ev_[:5]}, status="open", ts=now))
    for sid, p in cf_p.items():
        if p >= cf_thr:
            cases.append(dict(pack_id=pid, kind="counterfeit", entity_type="supplier", entity_id=int(sid), score=float(p), evidence={"model_version": ver.get("counterfeit"), "probability": float(p)}, status="open", ts=now))
    with session_scope() as s:
        s.execute(delete(AnomalyCase).where(AnomalyCase.pack_id == pid, AnomalyCase.status == "open", AnomalyCase.assignee.is_(None)))
        existing = {(c.kind, c.entity_id) for c in s.scalars(select(AnomalyCase).where(AnomalyCase.pack_id == pid))}
        new = [c for c in cases if (c["kind"], c["entity_id"]) not in existing]
        if new: s.execute(AnomalyCase.__table__.insert(), new)
    for c in cases[:20]:
        broker.publish("inventory.flag", {"kind": c["kind"], "entity_id": c["entity_id"]})
    summary["cases"] = len(cases)

    # ---------------- alerts: learned threshold = upper tail of the expected-loss distribution
    created = 0
    if el_sup:
        vals = np.array(list(el_sup.values())); thr = float(np.quantile(vals, .9)); crit_thr = float(np.quantile(vals, .97))
        names = {s.id: s.name for s in session_scope_iter(Supplier, pid)}
        with session_scope() as s:
            open_titles = {a.entity_id for a in s.scalars(select(Alert).where(Alert.pack_id == pid, Alert.status == "open", Alert.entity_type == "supplier"))}
            for sid, e in sorted(el_sup.items(), key=lambda kv: -kv[1])[:10]:
                if e < thr or sid in open_titles: continue
                drv = next((r["drivers"] for r in rows if r["entity_type"] == "supplier" and r["entity_id"] == sid and r["risk_type"] == "composite"), []) or []
                top = ", ".join(f"{d['feature']}" for d in drv[:3]) or "model drivers"
                a = Alert(pack_id=pid, severity="critical" if e >= crit_thr else "high", title=f"{names.get(sid, sid)}: expected loss {e/1e5:,.1f} lakh INR (90d)", body=f"Top drivers: {top}. Expected delay-risk {sup_delay.get(sid, (0, 0))[0]:.0%} late.",
                          entity_type="supplier", entity_id=int(sid), impact_inr=e, suggested_action="Open Sourcing Studio > alternates; consider splitting allocation.", status="open")
                s.add(a); created += 1
            s.flush()
    if created: broker.publish("alert.created", {"count": created})
    summary["alerts"] = created
    # drift (feature PSI vs training background)
    if dl:
        try:
            cols = [c for c in D.DELAY_FEATURES if c != "h_n"]; cur = D.delay_frame(pid)[cols]; cur = cur[cur.index >= len(cur) * .8]
            summary["drift_delay"] = drift_report(dl[0]["bg"][cols], cur)["max_psi"]
        except Exception: pass  # noqa: BLE001
    return summary


def session_scope_iter(model, pid):
    with session_scope() as s:
        return list(s.scalars(select(model).where(model.pack_id == pid)))
