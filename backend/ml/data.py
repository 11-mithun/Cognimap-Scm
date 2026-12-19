"""Data access + leakage-safe feature pipelines. Labels are read ONLY via labels(); never merged into feature frames."""
from __future__ import annotations
import json
import numpy as np
import pandas as pd
from sqlalchemy import text
from database import get_engine

MODE = {"road": 0, "rail": 1, "sea": 2, "air": 3}
CONTRACT = {"fixed": 0, "indexed": 1, "spot": 2}


def q(sql: str, **p) -> pd.DataFrame:
    with get_engine().connect() as c:
        return pd.read_sql(text(sql), c, params=p)


def pack_asof(pack_id: int) -> pd.Timestamp:
    cfg = q("select config from packs where id=:i", i=pack_id).config[0]
    cfg = json.loads(cfg) if isinstance(cfg, str) else cfg
    return pd.Timestamp(cfg["as_of"])


def labels(pack_id: int, kind: str) -> pd.DataFrame:
    d = q("select entity_type, entity_id, ts, detail from labels where pack_id=:p and kind=:k", p=pack_id, k=kind)
    if len(d):
        d["ts"] = pd.to_datetime(d.ts)
        d["detail"] = d.detail.map(lambda x: json.loads(x) if isinstance(x, str) else x)
    return d


def _prior_stats(df: pd.DataFrame, key: str, t_known: str, t_query: str, cols: list[str], window: int = 5) -> pd.DataFrame:
    """For each row: stats of rows with same key whose `t_known` < this row's `t_query` (strictly prior knowledge)."""
    out = {f"h_{c}_mean": np.full(len(df), np.nan) for c in cols}
    out.update({f"h_{c}_last{window}": np.full(len(df), np.nan) for c in cols})
    out["h_n"] = np.zeros(len(df))
    out["h_late_rate"] = np.full(len(df), np.nan)
    pos = {i: k for k, i in enumerate(df.index)}
    for _, g in df.groupby(key):
        known = g.dropna(subset=[t_known]).sort_values(t_known)
        if known.empty:
            continue
        kt = known[t_known].to_numpy(dtype="datetime64[ns]")
        idx = np.searchsorted(kt, g[t_query].to_numpy(dtype="datetime64[ns]"), side="left")
        rows = np.array([pos[i] for i in g.index])
        out["h_n"][rows] = idx
        for c in cols:
            v = known[c].to_numpy(float); cs = np.concatenate([[0], np.cumsum(v)])
            with np.errstate(invalid="ignore", divide="ignore"):
                m = np.where(idx > 0, cs[idx] / np.maximum(idx, 1), np.nan)
                lo = np.maximum(idx - window, 0)
                ml = np.where(idx > 0, (cs[idx] - cs[lo]) / np.maximum(idx - lo, 1), np.nan)
            out[f"h_{c}_mean"][rows] = m; out[f"h_{c}_last{window}"][rows] = ml
        if "delay_days" in cols:
            late = (known["delay_days"].to_numpy(float) > 2).astype(float); cl = np.concatenate([[0], np.cumsum(late)])
            with np.errstate(invalid="ignore", divide="ignore"):
                out["h_late_rate"][rows] = np.where(idx > 0, cl[idx] / np.maximum(idx, 1), np.nan)
    return pd.DataFrame(out, index=df.index)


def delay_frame(pack_id: int, include_open: bool = False) -> pd.DataFrame:
    o = q("""select o.id, o.part_id, o.supplier_id, o.lane_id, o.qty, o.unit_price, o.ordered_at, o.promised_at, o.received_at, o.status, o.delay_days,
                    o.weather_idx, o.port_congestion, o.reject_pct, sp.lead_time_days, sp.capacity_per_month, sp.contract_type, sp.moq,
                    l.mode, l.distance_km, s.tier, s.financial_proxy, s.broker_flag, p.criticality
             from orders o join supplier_parts sp on sp.supplier_id=o.supplier_id and sp.part_id=o.part_id and sp.pack_id=o.pack_id
             left join lanes l on l.id=o.lane_id join suppliers s on s.id=o.supplier_id join parts p on p.id=o.part_id
             where o.pack_id=:p""", p=pack_id)
    for c in ("ordered_at", "promised_at", "received_at"):
        o[c] = pd.to_datetime(o[c])
    o = o.sort_values("ordered_at").reset_index(drop=True)
    o["mode_i"] = o["mode"].map(MODE).fillna(0)
    o["contract_i"] = o.contract_type.map(CONTRACT).fillna(2)
    o["distance_km"] = o.distance_km.fillna(300.0)
    o["month"] = o.ordered_at.dt.month
    o["qty_ratio"] = o.qty / o.capacity_per_month.clip(lower=1)
    o["broker_flag"] = o.broker_flag.astype(int)
    h = _prior_stats(o, "supplier_id", "received_at", "ordered_at", ["delay_days", "reject_pct"])
    o = pd.concat([o, h], axis=1)
    if not include_open:
        o = o[o.status == "received"].reset_index(drop=True)
    return o


DELAY_FEATURES = ["mode_i", "distance_km", "lead_time_days", "qty", "qty_ratio", "weather_idx", "port_congestion", "month", "contract_i", "tier", "financial_proxy", "criticality",
                  "h_delay_days_mean", "h_delay_days_last5", "h_reject_pct_mean", "h_reject_pct_last5", "h_late_rate", "h_n"]


def supplier_snapshots(pack_id: int, step_days: int = 15, only_asof: bool = False) -> pd.DataFrame:
    """Per tier-1 supplier, per snapshot date: performance windows computed from orders RECEIVED before the date."""
    asof = pack_asof(pack_id)
    o = q("""select o.supplier_id, o.ordered_at, o.received_at, o.delay_days, o.reject_pct, o.qty*o.unit_price as value from orders o where o.pack_id=:p""", p=pack_id)
    o["received_at"] = pd.to_datetime(o.received_at); o["ordered_at"] = pd.to_datetime(o.ordered_at)
    s = q("""select s.id supplier_id, s.tier, s.financial_proxy, s.broker_flag, s.indigenous_pct, s.certs, s.category, s.source_metadata sm from suppliers s where s.pack_id=:p""", p=pack_id)
    s["n_certs"] = s.certs.map(lambda x: len(json.loads(x)) if isinstance(x, str) else len(x or []))
    s["importer"] = s.sm.map(lambda x: int(bool((json.loads(x) if isinstance(x, str) else x or {}).get("import"))))
    sp = q("select supplier_id, part_id from supplier_parts where pack_id=:p", p=pack_id)
    nsrc = sp.groupby("part_id").supplier_id.transform("count")
    sole = sp.assign(sole=(nsrc == 1)).groupby("supplier_id").agg(n_parts=("part_id", "count"), n_sole=("sole", "sum")).reset_index()
    s = s.merge(sole, on="supplier_id", how="left").fillna({"n_parts": 0, "n_sole": 0})
    s["sole_share"] = s.n_sole / s.n_parts.clip(lower=1)
    if o.empty:
        return pd.DataFrame()
    start = o.ordered_at.min() + pd.Timedelta(days=180 if (asof - o.ordered_at.min()).days > 400 else 90)
    dates = [asof] if only_asof else list(pd.date_range(start, asof - pd.Timedelta(days=1), freq=f"{step_days}D"))
    rows = []
    t1 = s[s.tier == 1].supplier_id.to_numpy()
    og = {k: g for k, g in o[o.received_at.notna()].groupby("supplier_id")}
    for sid in t1:
        g = og.get(sid)
        if g is None:
            continue
        for d in dates:
            w1 = g[(g.received_at < d) & (g.received_at >= d - pd.Timedelta(days=90))]
            w0 = g[(g.received_at < d - pd.Timedelta(days=90)) & (g.received_at >= d - pd.Timedelta(days=180))]
            if len(w1) < 2:
                continue
            r = dict(supplier_id=sid, snap=d, n90=len(w1), delay90=w1.delay_days.mean(), late90=(w1.delay_days > 2).mean(), rej90=w1.reject_pct.mean(), delay_prior=w0.delay_days.mean() if len(w0) else w1.delay_days.mean(),
                     rej_prior=w0.reject_pct.mean() if len(w0) else w1.reject_pct.mean(), delay_max90=w1.delay_days.max(), spend90=w1.value.sum())
            r["delay_trend"] = r["delay90"] - r["delay_prior"]; r["rej_trend"] = r["rej90"] - r["rej_prior"]
            rows.append(r)
    X = pd.DataFrame(rows)
    if X.empty:
        return X
    return X.merge(s.drop(columns=["certs", "sm"]), on="supplier_id", how="left")


SNAP_FEATURES = ["n90", "delay90", "late90", "rej90", "delay_trend", "rej_trend", "delay_max90", "financial_proxy", "n_certs", "broker_flag", "importer", "sole_share", "n_parts", "indigenous_pct", "tier"]


def failure_target(pack_id: int, X: pd.DataFrame, horizon=90) -> np.ndarray:
    lab = labels(pack_id, "supplier_failure")
    ft = lab.set_index("entity_id").ts.to_dict()
    return np.array([1 if (r.supplier_id in ft and r.snap < ft[r.supplier_id] <= r.snap + pd.Timedelta(days=horizon)) else 0 for r in X.itertuples()])


def commodity_frame(pack_id: int) -> pd.DataFrame:
    c = q("select key, date, value from commodity_series where pack_id=:p", p=pack_id)
    c["date"] = pd.to_datetime(c.date)
    return c.pivot(index="date", columns="key", values="value").sort_index()


def price_frame(pack_id: int, horizon=4) -> pd.DataFrame:
    ph = q("select supplier_part_id, date, price from price_history where pack_id=:p", p=pack_id)
    ph["date"] = pd.to_datetime(ph.date)
    sp = q("""select sp.id supplier_part_id, sp.contract_type, p.commodity_key, p.criticality from supplier_parts sp join parts p on p.id=sp.part_id where sp.pack_id=:p""", p=pack_id)
    com = commodity_frame(pack_id)
    ph = ph.merge(sp, on="supplier_part_id").sort_values(["supplier_part_id", "date"])
    ph["contract_i"] = ph.contract_type.map(CONTRACT)
    out = []
    for k, g in ph.groupby("supplier_part_id"):
        g = g.set_index("date").copy()
        ci = com[g.commodity_key.iloc[0]].reindex(g.index).ffill() if g.commodity_key.iloc[0] in com else pd.Series(1.0, index=g.index)
        for L in (1, 4, 8, 13):
            g[f"c_ret{L}"] = ci.pct_change(L)
            g[f"p_ret{L}"] = g.price.pct_change(L)
        g["c_vol8"] = ci.pct_change().rolling(8).std()
        g["woy"] = g.index.isocalendar().week.astype(int).to_numpy()
        g["target"] = g.price.shift(-horizon) / g.price - 1
        out.append(g.reset_index().assign(supplier_part_id=k))
    return pd.concat(out, ignore_index=True)


PRICE_FEATURES = ["contract_i", "c_ret1", "c_ret4", "c_ret8", "c_ret13", "p_ret1", "p_ret4", "p_ret8", "p_ret13", "c_vol8", "woy", "criticality"]


def weekly_demand(pack_id: int) -> pd.DataFrame:
    d = q("select part_id, date, demand_qty, order_qty from demand_history where pack_id=:p", p=pack_id)
    d["date"] = pd.to_datetime(d.date)
    d["wk"] = d.date.dt.to_period("W-SUN").dt.start_time
    return d.groupby(["part_id", "wk"]).agg(demand=("demand_qty", "sum"), orders=("order_qty", "sum")).reset_index().sort_values(["part_id", "wk"])


def demand_features(w: pd.DataFrame) -> pd.DataFrame:
    out = []
    for pid, g in w.groupby("part_id"):
        g = g.copy()
        for L in (1, 2, 3, 4, 8):
            g[f"lag{L}"] = g.demand.shift(L)
        g["lag52"] = g.demand.shift(52)
        g["m4"] = g.demand.shift(1).rolling(4).mean(); g["m8"] = g.demand.shift(1).rolling(8).mean(); g["sd8"] = g.demand.shift(1).rolling(8).std()
        g["ewma"] = g.demand.shift(1).ewm(span=6).mean()
        g["woy"] = g.wk.dt.isocalendar().week.astype(int).to_numpy()
        g["sin"] = np.sin(2 * np.pi * g.woy / 52); g["cos"] = np.cos(2 * np.pi * g.woy / 52)
        g["scale"] = g.demand.expanding().mean().shift(1)
        g["ord_ratio4"] = g.orders.shift(1).rolling(4).sum() / g.demand.shift(1).rolling(4).sum().clip(lower=1)
        g["target"] = g.demand
        out.append(g)
    return pd.concat(out, ignore_index=True)


DEMAND_FEATURES = ["lag1", "lag2", "lag3", "lag4", "lag8", "m4", "m8", "sd8", "ewma", "sin", "cos", "scale"]


def inventory_features(pack_id: int) -> pd.DataFrame:
    L = q("select part_id, location_id, ts, txn_type, qty, system_balance from inventory_ledger where pack_id=:p", p=pack_id)
    L["ts"] = pd.to_datetime(L.ts)
    dem = weekly_demand(pack_id)
    snaps = q("select part_id, location_id, ts, system_qty, counted_qty from inventory_snapshots where pack_id=:p", p=pack_id)
    rows = []
    sg = {k: g for k, g in snaps.groupby("part_id")}
    dg = {k: g for k, g in dem.groupby("part_id")}
    for (pid, loc), g in L.groupby(["part_id", "location_id"]):
        g = g.sort_values("ts")
        d = dg.get(pid)
        if d is None or len(d) < 8:
            continue
        issues = g[g.txn_type == "issue"].set_index("ts").qty.abs().resample("W-SUN").sum()
        recv = g[g.txn_type == "receipt"].qty.sum()
        adj = g[g.txn_type == "adjust"]
        n = len(d)
        dd = d.set_index(d.wk + pd.Timedelta(days=6)).demand
        al = pd.concat([issues.rename("iss"), dd.rename("dem")], axis=1).fillna(0)
        last = al.tail(13); full = al
        bal = g[g.txn_type.isin(["issue", "receipt"])].system_balance
        avg_bal = max(bal.mean(), 1.0); lam_w = max(d.demand.mean(), 1.0)
        implied_end = g.system_balance.iloc[0] + g.qty[g.txn_type.isin(["receipt", "issue"])].sum() if len(g) else 0
        s = sg.get(pid)
        cv = np.nan; cmin = np.nan
        if s is not None and s.counted_qty.notna().any():
            r = (s.counted_qty - s.system_qty) / lam_w
            cv, cmin = r.abs().mean(), r.min()
        zero = 0
        for v in (last.iss.to_numpy()[::-1]):
            if v <= 0.01 * lam_w: zero += 1
            else: break
        slope = np.polyfit(np.arange(len(bal)), bal.to_numpy(), 1)[0] if len(bal) > 3 else 0.0
        rows.append(dict(part_id=pid, location_id=loc, adj_rate=len(adj) / max(n, 1), adj_abs=adj.qty.abs().sum() / (lam_w * n), issue_dem_full=full.iss.sum() / max(full.dem.sum(), 1), issue_dem_last13=last.iss.sum() / max(last.dem.sum(), 1),
                         zero_streak=zero, bal_slope=slope / lam_w, bal_drift=(g.system_balance.iloc[-1] - implied_end) / avg_bal, count_var=0.0 if np.isnan(cv) else cv, count_min=0.0 if np.isnan(cmin) else cmin,
                         cover_weeks=g.system_balance.iloc[-1] / lam_w, n_ledger=len(g)))
    return pd.DataFrame(rows)


INV_FEATURES = ["adj_rate", "adj_abs", "issue_dem_full", "issue_dem_last13", "zero_streak", "bal_slope", "bal_drift", "count_var", "count_min", "cover_weeks"]


def phantom_demand_features(pack_id: int) -> pd.DataFrame:
    dh = q("select part_id, date, demand_qty, order_qty from demand_history where pack_id=:p", p=pack_id)
    dh["date"] = pd.to_datetime(dh.date)
    o = q("select id, part_id, supplier_id, qty, ordered_at from orders where pack_id=:p", p=pack_id)
    o["ordered_at"] = pd.to_datetime(o.ordered_at)
    rows = []
    og = {k: g.sort_values("ordered_at") for k, g in o.groupby("part_id")}
    for pid, g in dh.groupby("part_id"):
        g = g.sort_values("date")
        d28 = g.demand_qty.rolling(28).sum(); o28 = g.order_qty.rolling(28).sum()
        ratio = (o28 / d28.clip(lower=1)).dropna()
        if ratio.empty:
            continue
        w = g.set_index("date")[["demand_qty", "order_qty"]].resample("W").sum()
        og_ = og.get(pid)
        dup = 0
        if og_ is not None and len(og_) > 1:
            gap = og_.ordered_at.diff().dt.days.to_numpy()
            same = (og_.qty.diff().abs().to_numpy() < 1e-9) & (og_.supplier_id.diff().to_numpy() == 0)
            dup = int(((gap <= 1) & same).sum())
        rows.append(dict(part_id=pid, ratio_max28=ratio.max(), ratio_mean=ratio.mean(), ratio_last=ratio.iloc[-1], ratio_p95=ratio.quantile(.95), dup_orders=dup,
                         bullwhip=(w.order_qty.var() / max(w.demand_qty.var(), 1e-6)), ratio_excess_days=int((ratio > 1.4).sum())))
    return pd.DataFrame(rows)


PD_FEATURES = ["ratio_max28", "ratio_mean", "ratio_last", "ratio_p95", "dup_orders", "bullwhip", "ratio_excess_days"]
PRONE = {"electronics", "semiconductors", "passives", "pcb", "sensors", "memory", "storage_media", "networking", "servers", "breaker_parts", "bushings", "spares", "connectors"}


def counterfeit_features(pack_id: int) -> pd.DataFrame:
    import networkx as nx
    s = q("select id supplier_id, tier, category, certs, financial_proxy, broker_flag, indigenous_pct, source_metadata sm from suppliers where pack_id=:p", p=pack_id)
    s["n_certs"] = s.certs.map(lambda x: len(json.loads(x)) if isinstance(x, str) else len(x or []))
    s["importer"] = s.sm.map(lambda x: int(bool((json.loads(x) if isinstance(x, str) else x or {}).get("import"))))
    s["prone"] = s.category.isin(PRONE).astype(int); s["broker_flag"] = s.broker_flag.astype(int)
    sp = q("select supplier_id, part_id, price from supplier_parts where pack_id=:p", p=pack_id)
    med = sp.groupby("part_id").price.transform("median")
    sp["gap"] = sp.price / med - 1
    gap = sp.groupby("supplier_id").gap.agg(price_gap_mean="mean", price_gap_min="min").reset_index()
    links = q("select from_supplier_id a, to_supplier_id b from supplier_links where pack_id=:p", p=pack_id)
    G = nx.DiGraph(); G.add_nodes_from(s.supplier_id); G.add_edges_from(zip(links.a, links.b))
    bro = set(s.supplier_id[s.broker_flag == 1])
    dc = nx.degree_centrality(G)
    feats = []
    for sid in s.supplier_id:
        up = nx.ancestors(G, sid) if sid in G else set(); down = nx.descendants(G, sid) if sid in G else set()
        feats.append(dict(supplier_id=sid, broker_hops_up=len(up & bro), broker_hops_down=len(down & bro), deg_c=dc[sid], n_up=len(up), n_down=len(down)))
    X = s.merge(gap, on="supplier_id", how="left").merge(pd.DataFrame(feats), on="supplier_id").fillna({"price_gap_mean": 0, "price_gap_min": 0})
    return X


CF_FEATURES = ["tier", "n_certs", "financial_proxy", "broker_flag", "indigenous_pct", "importer", "prone", "price_gap_mean", "price_gap_min", "broker_hops_up", "broker_hops_down", "deg_c", "n_up", "n_down"]
