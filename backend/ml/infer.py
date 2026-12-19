"""Single-row inference helpers used by services/copilot (delay, price, RUL, alt ranking)."""
from __future__ import annotations
import json
import numpy as np
import pandas as pd
from ml import data as D, registry as R
from ml.train import alt_frame, ALT_F, mro_frame, MRO_F

_cache: dict = {}


def delay_for(pid: int, supplier_id: int, part_id: int, qty: float) -> dict:
    m = R.load(pid, "delay")
    if not m:
        return {"pred_days": None, "p_late": None, "source": "model unavailable"}
    art, v, mt = m
    key = (pid, v)
    if key not in _cache:
        _cache[key] = D.delay_frame(pid, include_open=True)
    fr = _cache[key]
    g = fr[(fr.supplier_id == supplier_id)]
    sp = D.q("""select sp.lead_time_days, sp.capacity_per_month, sp.contract_type, l.distance_km, l.mode, s.tier, s.financial_proxy, p.criticality from supplier_parts sp join suppliers s on s.id=sp.supplier_id join parts p on p.id=sp.part_id
                left join lanes l on l.id=sp.lane_id where sp.pack_id=:p and sp.supplier_id=:s and sp.part_id=:pt""", p=pid, s=supplier_id, pt=part_id)
    if sp.empty:
        return {"pred_days": None, "p_late": None, "source": "no quote for this supplier-part"}
    r = sp.iloc[0]
    row = {c: np.nan for c in art["features"]}
    last = g.sort_values("ordered_at").iloc[-1] if len(g) else None
    for c in ("weather_idx", "port_congestion", "h_delay_days_mean", "h_delay_days_last5", "h_reject_pct_mean", "h_reject_pct_last5", "h_late_rate", "h_n"):
        if last is not None: row[c] = last[c]
    row.update(mode_i=D.MODE.get(r["mode"], 0), distance_km=r.distance_km if pd.notna(r.distance_km) else 300.0, lead_time_days=r.lead_time_days, qty=qty, qty_ratio=qty / max(r.capacity_per_month, 1),
               month=pd.Timestamp(D.pack_asof(pid)).month, contract_i=D.CONTRACT.get(r.contract_type, 2), tier=r.tier, financial_proxy=r.financial_proxy, criticality=r.criticality)
    X = pd.DataFrame([row])[art["features"]]
    return {"pred_days": float(max(art["reg"].predict(X)[0], 0)), "p_late": float(art["clf"].predict_proba(X)[0, 1]), "model_version": v, "source": "delay model"}


def fail_prob(pid: int) -> dict[int, float]:
    out = {}
    for r in D.q("select entity_id, score from risk_scores where pack_id=:p and entity_type='supplier' and risk_type='failure'", p=pid).itertuples():
        out[int(r.entity_id)] = float(r.score)
    return out


def rank_alternates(pid: int, part_id: int, top=8) -> list[dict]:
    m = R.load(pid, "alt_ranker")
    part = D.q("select id, category, unit_cost, source_metadata sm from parts where pack_id=:p and id=:i", p=pid, i=part_id)
    if part.empty:
        return []
    cat = part.category[0]
    sup = D.q("select id, name, tier, financial_proxy, indigenous_pct, broker_flag, certs, capabilities, category, location_id, source_metadata sm from suppliers where pack_id=:p and tier=1", p=pid)
    j = lambda x: json.loads(x) if isinstance(x, str) else (x or {})
    sup = sup[sup.capabilities.map(lambda x: cat in j(x)) | (sup.category == cat)]
    quotes = D.q("select supplier_id, price, lead_time_days, capacity_per_month, localised_pct, lane_id from supplier_parts where pack_id=:p and part_id=:i", p=pid, i=part_id).set_index("supplier_id")
    lane = D.q("select id, distance_km from lanes where pack_id=:p", p=pid).set_index("id").distance_km
    vol = j(part.sm[0]).get("monthly_volume", 100.0)
    minp = quotes.price.min() if len(quotes) else np.nan
    risk = D.q("select entity_id, score, expected_loss_inr from risk_scores where pack_id=:p and entity_type='supplier' and risk_type='composite'", p=pid).set_index("entity_id")
    rows = []
    for s in sup.itertuples():
        q = quotes.loc[s.id] if s.id in quotes.index else None
        rows.append(dict(supplier_id=int(s.id), name=s.name, has_quote=q is not None, price=None if q is None else float(q.price), price_ratio=np.nan if q is None else q.price / minp, lead_time_days=np.nan if q is None else q.lead_time_days,
                         cap_ratio=np.nan if q is None else q.capacity_per_month / max(vol, 1), dist_km=np.nan if q is None or pd.isna(q.lane_id) else float(lane.get(int(q.lane_id), np.nan)), n_certs=len(j(s.certs)), financial_proxy=s.financial_proxy,
                         indigenous_pct=s.indigenous_pct, tier=s.tier, importer=int(bool(j(s.sm).get("import"))), broker_flag=int(s.broker_flag), cat_match=1, localised_pct=None if q is None else float(q.localised_pct),
                         risk_pct=float(risk.score.get(s.id, np.nan)) if s.id in risk.index else None, expected_loss_inr=float(risk.expected_loss_inr.get(s.id, 0)) if s.id in risk.index else None))
    if not rows:
        return []
    df = pd.DataFrame(rows)
    df["suitability"] = m[0]["model"].predict(df[ALT_F]) if m else np.nan
    df = df.sort_values("suitability", ascending=False).head(top)
    return json.loads(df.replace({np.nan: None}).to_json(orient="records"))


def rul(pid: int) -> pd.DataFrame:
    m = R.load(pid, "mro_rul")
    f = mro_frame(pid)
    if not m or f.empty:
        return pd.DataFrame()
    art = m[0]
    f["rul_days"] = np.expm1(art["reg"].predict(f[MRO_F])).clip(0)
    f["p_fail90"] = art["clf"].predict_proba(f[MRO_F])[:, 1]
    return f
