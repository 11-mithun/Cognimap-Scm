"""Training CLI + library.  python -m ml.train --pack daimler [--model all|delay|failure|price|demand|sudden|phantom_inv|phantom_demand|counterfeit|news|composite|alt_ranker|mro_rul]
Every model reports metrics vs a naive baseline, a pass/fail gate, and (where available) real-benchmark results."""
from __future__ import annotations
import argparse, hashlib, json, logging, warnings
from datetime import datetime
from pathlib import Path
import joblib
import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier, LGBMRegressor, LGBMRanker
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import IsolationForest
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import average_precision_score, brier_score_loss, mean_absolute_error, ndcg_score, roc_auc_score
from sklearn.model_selection import GroupKFold, StratifiedKFold
from sklearn.neural_network import MLPRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import RobustScaler, StandardScaler
from sklearn.impute import SimpleImputer
from config import ROOT, get_settings
from database import session_scope
from ml import data as D, registry as R
from ml.evidence import reliability, gain_importance
from ml.benchmarks import eval_ai4i, eval_dataco
from models.tables import Pack

warnings.filterwarnings("ignore")
log = logging.getLogger("ml.train")
SEED = 7


def nj() -> int:
    return max(1, min(get_settings().max_workers, 2))


def lgbm_reg(**kw):
    return LGBMRegressor(n_estimators=kw.pop("n", 300), learning_rate=.05, num_leaves=kw.pop("leaves", 31), min_child_samples=kw.pop("mcs", 20), subsample=.8, subsample_freq=1, colsample_bytree=.8, n_jobs=nj(), random_state=SEED, verbose=-1, **kw)


def lgbm_clf(**kw):
    return LGBMClassifier(n_estimators=kw.pop("n", 250), learning_rate=.05, num_leaves=kw.pop("leaves", 15), min_child_samples=kw.pop("mcs", 15), subsample=.8, subsample_freq=1, colsample_bytree=.8, n_jobs=nj(), random_state=SEED, verbose=-1, **kw)


def ece(y, p, bins=10):
    b = np.clip((p * bins).astype(int), 0, bins - 1); e = 0.0
    for k in range(bins):
        m = b == k
        if m.any():
            e += m.mean() * abs(y[m].mean() - p[m].mean())
    return float(e)


def pinball(y, q, a):
    d = y - q
    return float(np.mean(np.maximum(a * d, (a - 1) * d)))


def prec_at_k(score, truth_idx_mask, k):
    top = np.argsort(-score)[:k]
    return float(truth_idx_mask[top].mean())


def gate(passed: bool, rule: str) -> dict:
    return {"passed": bool(passed), "rule": rule}


def export_onnx(model, n_features: int, path: Path) -> bool:
    try:
        from onnxmltools import convert_lightgbm
        from onnxmltools.convert.common.data_types import FloatTensorType
        onx = convert_lightgbm(model, initial_types=[("input", FloatTensorType([None, n_features]))], target_opset=15, zipmap=False) if "zipmap" in convert_lightgbm.__code__.co_varnames else convert_lightgbm(model, initial_types=[("input", FloatTensorType([None, n_features]))], target_opset=15)
        path.write_bytes(onx.SerializeToString())
        return True
    except Exception as e:  # noqa: BLE001
        log.warning("onnx export skipped: %s", e)
        return False


# ---------------------------------------------------------------- 1 delay
def train_delay(pid, out: Path):
    df = D.delay_frame(pid)
    if len(df) < 120:
        return None, {"skipped": f"only {len(df)} received orders"}
    t = df.ordered_at.quantile(.75)
    tr = df[(df.ordered_at < t) & (df.received_at < t)]; te = df[df.ordered_at >= t]
    F = D.DELAY_FEATURES
    reg = lgbm_reg().fit(tr[F], tr.delay_days)
    late_tr = (tr.delay_days > 2).astype(int)
    clf = lgbm_clf().fit(tr[F], late_tr)
    cal = None
    if late_tr.sum() >= 40 and (1 - late_tr).sum() >= 40:
        cal = CalibratedClassifierCV(lgbm_clf(), cv=3, method="isotonic").fit(tr[F], late_tr)
    pred = np.clip(reg.predict(te[F]), 0, None)
    lane_mean = tr.groupby("lane_id").delay_days.mean(); gm = tr.delay_days.mean()
    base = te.lane_id.map(lane_mean).fillna(gm)
    yl = (te.delay_days > 2).astype(int).to_numpy()
    pl = (cal or clf).predict_proba(te[F])[:, 1]
    m = {"mae": float(mean_absolute_error(te.delay_days, pred)), "mae_lane_baseline": float(mean_absolute_error(te.delay_days, base)), "mae_global_baseline": float(mean_absolute_error(te.delay_days, np.full(len(te), gm))),
         "pr_auc_late": float(average_precision_score(yl, pl)) if yl.sum() else None, "pr_auc_baseline_prevalence": float(yl.mean()), "brier": float(brier_score_loss(yl, pl)), "ece": ece(yl, pl),
         "n_train": int(len(tr)), "n_test": int(len(te))}
    m["reliability"] = reliability(yl, pl)
    m["feature_gain"] = gain_importance(reg, F)
    m["feature_gain_target"] = "Delivery delay in days"
    m["gate"] = gate(m["mae"] < m["mae_lane_baseline"] and (m["pr_auc_late"] or 0) > m["pr_auc_baseline_prevalence"], "MAE < lane-mean baseline and PR-AUC > prevalence")
    final_reg = lgbm_reg().fit(df[F], df.delay_days); final_clf = (CalibratedClassifierCV(lgbm_clf(), cv=3, method="isotonic") if cal else lgbm_clf()).fit(df[F], (df.delay_days > 2).astype(int))
    onnx_ok = export_onnx(final_reg, len(F), out / "delay_reg.onnx"); m["onnx"] = onnx_ok
    # SHAP reference: keep a tiny background sample
    return {"reg": final_reg, "clf": final_clf, "features": F, "bg": df[F].sample(min(200, len(df)), random_state=SEED)}, m


# ---------------------------------------------------------------- 2 supplier failure
def _fail_pipe_lr():
    return make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), LogisticRegression(max_iter=500, class_weight="balanced"))


def train_failure(pid, out):
    X = D.supplier_snapshots(pid)
    if X.empty:
        return None, {"skipped": "no snapshots"}
    y = D.failure_target(pid, X)
    F = D.SNAP_FEATURES
    t = X.snap.quantile(.7)
    trm = (X.snap + pd.Timedelta(days=90) <= t).to_numpy(); tem = (X.snap >= t).to_numpy()
    if y[trm].sum() < 4 or y[tem].sum() < 2:
        return None, {"skipped": f"too few failures (train {int(y[trm].sum())}, test {int(y[tem].sum())}); use size medium/large"}
    base_lr = _fail_pipe_lr().fit(X.loc[trm, F], y[trm])
    ncv = 3 if y[trm].sum() >= 9 else 2
    mdl = CalibratedClassifierCV(lgbm_clf(leaves=7, mcs=10, n=150), cv=ncv, method="sigmoid").fit(X.loc[trm, F], y[trm])
    p = mdl.predict_proba(X.loc[tem, F])[:, 1]; pb = base_lr.predict_proba(X.loc[tem, F])[:, 1]; yt = y[tem]
    m = {"pr_auc": float(average_precision_score(yt, p)), "pr_auc_logistic_baseline": float(average_precision_score(yt, pb)), "prevalence": float(yt.mean()), "auc": float(roc_auc_score(yt, p)) if 0 < yt.sum() < len(yt) else None,
         "brier": float(brier_score_loss(yt, p)), "n_train": int(trm.sum()), "n_test": int(tem.sum()), "positives_test": int(yt.sum())}
    m["reliability"] = reliability(yt, p)
    m["ece"] = ece(yt, p)
    m["gate"] = gate(m["pr_auc"] >= m["pr_auc_logistic_baseline"] * 0.95, "PR-AUC >= logistic baseline (within 5%)")
    final = CalibratedClassifierCV(lgbm_clf(leaves=7, mcs=10, n=150), cv=ncv, method="sigmoid").fit(X[F], y)
    raw = lgbm_clf(leaves=7, mcs=10, n=150).fit(X[F], y)
    return {"model": final, "raw": raw, "features": F, "bg": X[F].sample(min(150, len(X)), random_state=SEED)}, m


# ---------------------------------------------------------------- 3 price quantiles
def train_price(pid, out):
    f = D.price_frame(pid)
    F = D.PRICE_FEATURES
    f = f.dropna(subset=["target", "p_ret13"]).reset_index(drop=True)
    if len(f) < 300:
        return None, {"skipped": "not enough price history"}
    t = f.date.quantile(.75)
    tr = f[f.date + pd.Timedelta(weeks=4) < t]; te = f[f.date >= t]
    # conformalised quantile regression: widen [p10,p90] by the calibration-set conformity quantile so coverage holds out of sample
    cut = tr.date.quantile(.8); fit, cal = tr[tr.date < cut], tr[tr.date >= cut]
    qs = {a: lgbm_reg(n=200, leaves=15, objective="quantile", alpha=a).fit(fit[F], fit.target) for a in (.1, .5, .9)}
    lo_c, hi_c = qs[.1].predict(cal[F]), qs[.9].predict(cal[F])
    conf = np.maximum(lo_c - cal.target.to_numpy(), cal.target.to_numpy() - hi_c)
    adj = float(max(np.quantile(conf, min(1.0, .8 * (1 + 1 / len(conf)))), 0.0))
    preds = {a: qs[a].predict(te[F]) for a in (.1, .5, .9)}
    preds[.1] = preds[.1] - adj; preds[.9] = preds[.9] + adj
    base = {a: float(np.quantile(tr.target, a)) for a in (.1, .5, .9)}
    m = {"pinball_p50": pinball(te.target.to_numpy(), preds[.5], .5), "pinball_p50_baseline": pinball(te.target.to_numpy(), np.full(len(te), base[.5]), .5),
         "pinball_p10": pinball(te.target.to_numpy(), preds[.1], .1), "pinball_p90": pinball(te.target.to_numpy(), preds[.9], .9), "conformal_adjustment": adj,
         "coverage_80": float(((te.target >= preds[.1]) & (te.target <= preds[.9])).mean()), "n_train": int(len(tr)), "n_test": int(len(te)), "horizon_weeks": 4}
    m["gate"] = gate(m["pinball_p50"] < m["pinball_p50_baseline"] and .65 <= m["coverage_80"] <= .93, "p50 pinball < unconditional baseline and 80% interval coverage within 65-93%")
    fin = {a: lgbm_reg(n=200, leaves=15, objective="quantile", alpha=a).fit(f[F], f.target) for a in (.1, .5, .9)}
    onnx_ok = export_onnx(fin[.5], len(F), out / "price_p50.onnx"); m["onnx"] = onnx_ok
    return {"q": fin, "adj": adj, "features": F, "bg": f[F].sample(min(200, len(f)), random_state=SEED)}, m


# ---------------------------------------------------------------- 4 demand
def _dnorm(d: pd.DataFrame):
    X = d[D.DEMAND_FEATURES].copy(); sc = d.scale.clip(lower=1)
    for c in ("lag1", "lag2", "lag3", "lag4", "lag8", "m4", "m8", "sd8", "ewma"):
        X[c] = X[c] / sc
    return X, sc


def train_demand(pid, out):
    w = D.demand_features(D.weekly_demand(pid))
    w = w.dropna(subset=["lag8", "m8", "scale", "ewma"]).reset_index(drop=True)
    if len(w) < 200:
        return None, {"skipped": "not enough weekly demand rows"}
    t = w.wk.quantile(.75)
    tr, te = w[w.wk < t], w[w.wk >= t]
    Xt, st = _dnorm(tr); Xe, se = _dnorm(te)
    mdl = lgbm_reg(n=250, leaves=15).fit(Xt, tr.target / st)
    p = np.clip(mdl.predict(Xe) * se, 0, None)
    wape = lambda yhat: float(np.abs(te.target - yhat).sum() / max(te.target.sum(), 1))
    base = {"naive_lag1": wape(te.lag1.fillna(te.m4)), "mean4": wape(te.m4)}
    if te.lag52.notna().mean() > .5:
        base["seasonal_naive_52"] = wape(te.lag52.fillna(te.m4))
    m = {"wape": wape(p), "wape_baselines": base, "n_train": int(len(tr)), "n_test": int(len(te))}
    m["gate"] = gate(m["wape"] < min(base.values()), "WAPE < best naive baseline (lag1 / 4-week mean / seasonal-naive)")
    Xa, sa = _dnorm(w); fin = lgbm_reg(n=250, leaves=15).fit(Xa, w.target / sa)
    return {"model": fin, "features": D.DEMAND_FEATURES}, m


# ---------------------------------------------------------------- 5 sudden demand
def _sudden_frame(pid):
    w = D.demand_features(D.weekly_demand(pid)).dropna(subset=["ewma", "sd8", "m8"]).copy()
    w["z"] = (w.demand - w.ewma) / (w.sd8 + 1.0)
    w["ord_over_ewma"] = w.orders / w.ewma.clip(lower=1)
    w["dem_over_ewma"] = w.demand / w.ewma.clip(lower=1)
    w["z_lag1"] = w.groupby("part_id").z.shift(1).fillna(0)
    lab = D.labels(pid, "sudden_demand")
    w["y"] = 0
    for r in lab.itertuples():
        w.loc[(w.part_id == r.entity_id) & (w.wk + pd.Timedelta(days=6) >= r.ts) & (w.wk <= r.ts + pd.Timedelta(days=14)), "y"] = 1
    return w.reset_index(drop=True)


SUD_F = ["z", "ord_over_ewma", "dem_over_ewma", "z_lag1", "ord_ratio4"]


def train_sudden(pid, out):
    w = _sudden_frame(pid)
    t = w.wk.quantile(.7); tr, te = w[w.wk < t], w[w.wk >= t]
    if tr.y.sum() < 3 or te.y.sum() < 1:
        return None, {"skipped": f"too few spike weeks (train {int(tr.y.sum())}, test {int(te.y.sum())})"}
    clf = lgbm_clf(leaves=7, mcs=8, n=150).fit(tr[SUD_F], tr.y)
    p = clf.predict_proba(te[SUD_F])[:, 1]
    m = {"pr_auc": float(average_precision_score(te.y, p)), "pr_auc_abs_z_baseline": float(average_precision_score(te.y, te.z.abs())), "prevalence": float(te.y.mean()), "n_train": int(len(tr)), "n_test": int(len(te)), "positives_test": int(te.y.sum())}
    m["reliability"] = reliability(te.y.to_numpy(), p)
    m["ece"] = ece(te.y.to_numpy(), p)
    m["feature_gain"] = gain_importance(clf, SUD_F)
    m["feature_gain_target"] = "Demand spike"
    m["gate"] = gate(m["pr_auc"] >= m["pr_auc_abs_z_baseline"] * 0.9, "PR-AUC >= |z| baseline (within 10%)")
    return {"model": lgbm_clf(leaves=7, mcs=8, n=150).fit(w[SUD_F], w.y), "features": SUD_F}, m


# ---------------------------------------------------------------- 6/7 unsupervised anomaly (IsolationForest + autoencoder)
def _fit_anomaly(X: np.ndarray, seed=SEED):
    sc = make_pipeline(SimpleImputer(strategy="median"), RobustScaler()).fit(X)
    Z = np.clip(sc.transform(X), -8, 8)
    iso = IsolationForest(n_estimators=200, contamination="auto", random_state=seed, n_jobs=nj()).fit(Z)
    ae = MLPRegressor(hidden_layer_sizes=(max(4, X.shape[1] // 2), 3, max(4, X.shape[1] // 2)), max_iter=600, random_state=seed, early_stopping=False).fit(Z, Z)
    return {"scaler": sc, "iso": iso, "ae": ae}


def anomaly_score(m: dict, X: np.ndarray) -> np.ndarray:
    Z = np.clip(m["scaler"].transform(X), -8, 8)
    a = -m["iso"].score_samples(Z); b = ((m["ae"].predict(Z) - Z) ** 2).mean(1)
    ra, rb = pd.Series(a).rank(pct=True).to_numpy(), pd.Series(b).rank(pct=True).to_numpy()
    return (ra + rb) / 2


def _eval_anomaly(df, ids_col, truth_ids, score):
    truth = df[ids_col].isin(truth_ids).to_numpy(); k = max(int(truth.sum()), 1)
    m = {"n": int(len(df)), "positives": int(truth.sum()), "prevalence": float(truth.mean()), "precision_at_k": prec_at_k(score, truth, k)}
    top2 = np.argsort(-score)[: 2 * k]; m["recall_at_2k"] = float(truth[top2].sum() / max(truth.sum(), 1))
    m["auc"] = float(roc_auc_score(truth, score)) if 0 < truth.sum() < len(truth) else None
    return m


def train_phantom_inv(pid, out):
    f = D.inventory_features(pid)
    if len(f) < 15:
        return None, {"skipped": "too few tracked SKUs"}
    mdl = _fit_anomaly(f[D.INV_FEATURES].to_numpy(float))
    s = anomaly_score(mdl, f[D.INV_FEATURES].to_numpy(float))
    truth = set(D.labels(pid, "phantom_stock").entity_id)
    m = _eval_anomaly(f, "part_id", truth, s) if truth else {"note": "no labels"}
    m["gate"] = gate(m.get("precision_at_k", 0) >= 1.5 * m.get("prevalence", 1) if truth else True, "precision@k >= 1.5x base rate on injected phantom_stock labels")
    m["label_note"] = "Evaluation on simulator-injected labels measures learning of the simulator, not real-world accuracy."
    return {**mdl, "features": D.INV_FEATURES, "ref": f[D.INV_FEATURES]}, m


def train_phantom_demand(pid, out):
    f = D.phantom_demand_features(pid)
    if len(f) < 15:
        return None, {"skipped": "too few parts"}
    mdl = _fit_anomaly(f[D.PD_FEATURES].to_numpy(float))
    s = anomaly_score(mdl, f[D.PD_FEATURES].to_numpy(float))
    o = D.q("select id, part_id from orders where pack_id=:p", p=pid)
    ghost = set(D.labels(pid, "ghost_demand").entity_id)
    dup = set(o[o.id.isin(D.labels(pid, "duplicate_order").entity_id)].part_id)
    truth = ghost | dup
    m = _eval_anomaly(f, "part_id", truth, s) if truth else {"note": "no labels"}
    m["gate"] = gate(m.get("precision_at_k", 0) >= 1.5 * m.get("prevalence", 1) if truth else True, "precision@k >= 1.5x base rate on injected ghost/duplicate labels")
    return {**mdl, "features": D.PD_FEATURES, "ref": f[D.PD_FEATURES]}, m


# ---------------------------------------------------------------- 8 counterfeit
def train_counterfeit(pid, out):
    X = D.counterfeit_features(pid); F = D.CF_FEATURES
    y = X.supplier_id.isin(D.labels(pid, "counterfeit_supplier").entity_id).astype(int).to_numpy()
    if y.sum() < 3:
        return None, {"skipped": f"only {int(y.sum())} counterfeit-risk suppliers; use size medium/large"}
    k = int(min(5, y.sum())); oof = np.zeros(len(X))
    for tr, te in StratifiedKFold(k, shuffle=True, random_state=SEED).split(X[F], y):
        oof[te] = lgbm_clf(leaves=7, mcs=5, n=120).fit(X.iloc[tr][F], y[tr]).predict_proba(X.iloc[te][F])[:, 1]
    from sklearn.metrics import precision_recall_curve
    pr, rc, th = precision_recall_curve(y, oof); f1 = 2 * pr * rc / np.clip(pr + rc, 1e-9, None); thr = float(th[int(np.nanargmax(f1[:-1]))]) if len(th) else .5
    m = {"pr_auc_oof": float(average_precision_score(y, oof)), "pr_auc_broker_baseline": float(average_precision_score(y, X.broker_flag)), "prevalence": float(y.mean()), "auc_oof": float(roc_auc_score(y, oof)), "threshold_f1": thr, "n": int(len(X)), "positives": int(y.sum())}
    m["gate"] = gate(m["pr_auc_oof"] > m["pr_auc_broker_baseline"], "OOF PR-AUC > broker-flag baseline")
    fin = lgbm_clf(leaves=7, mcs=5, n=120).fit(X[F], y)
    return {"model": fin, "features": F, "threshold": thr, "bg": X[F]}, m


# ---------------------------------------------------------------- 9 news relevance
def train_news(pid, out):
    ev = D.q("select id, text, tone, ts from events where pack_id=:p and kind='news'", p=pid)
    lab = D.labels(pid, "news_relevant")
    if ev.empty or lab.empty:
        return None, {"skipped": "no news"}
    lab = lab.assign(id=lab.entity_id, relevant=lab.detail.map(lambda d: int(d["relevant"])), severity=lab.detail.map(lambda d: d["severity"]))[["id", "relevant", "severity"]]
    ev = ev.merge(lab, on="id"); ev["ts"] = pd.to_datetime(ev.ts); ev = ev.sort_values("ts").reset_index(drop=True)
    from scipy.sparse import hstack, csr_matrix
    from sklearn.feature_extraction.text import TfidfVectorizer
    enc = "tfidf"
    n = int(len(ev) * .75); tr, te = ev.iloc[:n], ev.iloc[n:]
    vec = TfidfVectorizer(ngram_range=(1, 2), min_df=2, sublinear_tf=True).fit(tr.text)
    mk = lambda d: hstack([vec.transform(d.text), csr_matrix(d[["tone"]].to_numpy() / 10)]).tocsr()
    clf = LogisticRegression(max_iter=1000, C=3).fit(mk(tr), tr.relevant)
    base = LogisticRegression(max_iter=500).fit(tr[["tone"]], tr.relevant)
    pr = clf.predict_proba(mk(te))[:, 1]
    sev = Ridge(alpha=1.0).fit(mk(tr[tr.relevant == 1]), tr[tr.relevant == 1].severity)
    m = {"auc": float(roc_auc_score(te.relevant, pr)), "auc_tone_baseline": float(roc_auc_score(te.relevant, base.predict_proba(te[["tone"]])[:, 1])), "encoder": enc, "n_train": int(len(tr)), "n_test": int(len(te)),
         "note": "TF-IDF head used; swap to MiniLM embeddings when sentence-transformers weights are available locally."}
    m["gate"] = gate(m["auc"] > m["auc_tone_baseline"], "AUC > tone-only baseline")
    vec2 = TfidfVectorizer(ngram_range=(1, 2), min_df=2, sublinear_tf=True).fit(ev.text)
    mk2 = lambda d: hstack([vec2.transform(d.text), csr_matrix(d[["tone"]].to_numpy() / 10)]).tocsr()
    return {"vec": vec2, "clf": LogisticRegression(max_iter=1000, C=3).fit(mk2(ev), ev.relevant), "sev": Ridge(alpha=1.0).fit(mk2(ev[ev.relevant == 1]), ev[ev.relevant == 1].severity)}, m


# ---------------------------------------------------------------- 10 composite (expected loss INR)
def impact_params() -> dict:
    d = pd.read_csv(ROOT / "data" / "policy" / "impact_params.csv")
    return dict(zip(d.param, d.value))


def realised_loss(pid, X: pd.DataFrame) -> np.ndarray:
    ip = impact_params()
    o = D.q("""select o.supplier_id, o.ordered_at, o.qty*o.unit_price v, o.delay_days, o.reject_pct, p.criticality from orders o join parts p on p.id=o.part_id where o.pack_id=:p and o.received_at is not null""", p=pid)
    o["ordered_at"] = pd.to_datetime(o.ordered_at)
    o["loss"] = o.v * (ip["delay_cost_pct_per_day"] * o.delay_days * (1 + ip["criticality_multiplier"] * o.criticality) + ip["reject_cost_multiplier"] * o.reject_pct / 100)
    fail = D.labels(pid, "supplier_failure").set_index("entity_id").ts.to_dict()
    g = {k: v for k, v in o.groupby("supplier_id")}
    out = []
    for r in X.itertuples():
        w = g.get(r.supplier_id)
        if w is None:
            out.append(0.0); continue
        w = w[(w.ordered_at > r.snap) & (w.ordered_at <= r.snap + pd.Timedelta(days=90))]
        l = w.loss.sum()
        if r.supplier_id in fail and r.snap < fail[r.supplier_id] <= r.snap + pd.Timedelta(days=90):
            l += ip["failure_loss_pct_of_spend"] * max(w.v.sum(), r.spend90)
        out.append(float(l))
    return np.array(out)


def composite_features(pid, X: pd.DataFrame, fail_prob: np.ndarray) -> pd.DataFrame:
    crit = D.q("select sp.supplier_id, avg(p.criticality) crit, count(*) nparts from supplier_parts sp join parts p on p.id=sp.part_id where sp.pack_id=:p group by sp.supplier_id", p=pid)
    X = X.merge(crit, on="supplier_id", how="left")
    X["fail_prob"] = fail_prob
    X["crit_spend"] = X.spend90 * X.crit.fillna(.5)
    return X


COMP_F = D.SNAP_FEATURES + ["fail_prob", "crit", "spend90", "crit_spend"]


def train_composite(pid, out):
    X = D.supplier_snapshots(pid)
    if X.empty:
        return None, {"skipped": "no snapshots"}
    asof = D.pack_asof(pid)
    y_f = D.failure_target(pid, X)
    # out-of-fold failure probability (group by supplier) so the stacker never sees in-sample predictions
    oof = np.zeros(len(X))
    gk = GroupKFold(n_splits=min(4, X.supplier_id.nunique()))
    for tr, te in gk.split(X, y_f, X.supplier_id):
        if y_f[tr].sum() >= 3:
            oof[te] = lgbm_clf(leaves=7, mcs=10, n=100).fit(X.iloc[tr][D.SNAP_FEATURES], y_f[tr]).predict_proba(X.iloc[te][D.SNAP_FEATURES])[:, 1]
    X = composite_features(pid, X, oof)
    ok = (X.snap + pd.Timedelta(days=90) <= asof).to_numpy()
    Xk = X[ok].reset_index(drop=True)
    if len(Xk) < 60:
        return None, {"skipped": "not enough matured snapshots"}
    y = np.log1p(realised_loss(pid, Xk) / 1000.0)
    t = Xk.snap.quantile(.7)
    trm = (Xk.snap + pd.Timedelta(days=90) <= t).to_numpy(); tem = (Xk.snap >= t).to_numpy()
    mdl = lgbm_reg(n=250, leaves=7, mcs=10).fit(Xk.loc[trm, COMP_F], y[trm])
    p = mdl.predict(Xk.loc[tem, COMP_F])
    from scipy.stats import spearmanr
    rho = float(spearmanr(p, y[tem]).statistic); rho_b = float(spearmanr(Xk.loc[tem, "spend90"], y[tem]).statistic)
    m = {"spearman": rho, "spearman_spend_baseline": rho_b, "mae_log": float(mean_absolute_error(y[tem], p)), "n_train": int(trm.sum()), "n_test": int(tem.sum()),
         "note": "Target = realised loss in simulation over next 90 days; impact rates come from data/policy/impact_params.csv (assumptions, editable)."}
    m["gate"] = gate(rho > rho_b, "rank correlation with realised loss > spend-only baseline")
    fin = lgbm_reg(n=250, leaves=7, mcs=10).fit(Xk[COMP_F], y)
    fail_final = lgbm_clf(leaves=7, mcs=10, n=100).fit(X[D.SNAP_FEATURES], y_f) if y_f.sum() >= 3 else None
    return {"model": fin, "fail": fail_final, "features": COMP_F, "bg": Xk[COMP_F].sample(min(150, len(Xk)), random_state=SEED)}, m


# ---------------------------------------------------------------- 11 alt-supplier ranker
ALT_F = ["price_ratio", "lead_time_days", "cap_ratio", "dist_km", "n_certs", "financial_proxy", "indigenous_pct", "tier", "importer", "broker_flag", "cat_match"]


def alt_frame(pid) -> pd.DataFrame:
    sp = D.q("""select sp.id spid, sp.part_id, sp.supplier_id, sp.price, sp.lead_time_days, sp.capacity_per_month, l.distance_km dist_km, s.financial_proxy, s.indigenous_pct, s.tier, s.broker_flag, s.certs, s.category scat, s.source_metadata sm,
                     p.category pcat, p.source_metadata pm, p.unit_cost from supplier_parts sp join suppliers s on s.id=sp.supplier_id join parts p on p.id=sp.part_id left join lanes l on l.id=sp.lane_id where sp.pack_id=:p""", p=pid)
    j = lambda x: json.loads(x) if isinstance(x, str) else (x or {})
    sp["n_certs"] = sp.certs.map(lambda x: len(j(x))); sp["importer"] = sp.sm.map(lambda x: int(bool(j(x).get("import"))))
    sp["vol"] = sp.pm.map(lambda x: j(x).get("monthly_volume", 100.0))
    sp["cap_ratio"] = sp.capacity_per_month / sp.vol.clip(lower=1)
    sp["cat_match"] = (sp.scat == sp.pcat).astype(int); sp["broker_flag"] = sp.broker_flag.astype(int)
    sp["price_ratio"] = sp.price / sp.groupby("part_id").price.transform("min")
    return sp


def train_alt_ranker(pid, out):
    sp = alt_frame(pid)
    o = D.q("select supplier_id, part_id, delay_days, reject_pct from orders where pack_id=:p and received_at is not null", p=pid)
    perf = o.groupby(["supplier_id", "part_id"]).agg(d=("delay_days", "mean"), r=("reject_pct", "mean"), n=("delay_days", "count")).reset_index()
    sp = sp.merge(perf, on=["supplier_id", "part_id"], how="left")
    cnt = sp.groupby("part_id").d.transform(lambda s: s.notna().sum())
    g = sp[(sp.groupby("part_id").spid.transform("count") >= 2) & (cnt >= 2) & sp.d.notna()].copy()
    if g.part_id.nunique() < 12:
        return None, {"skipped": "too few multi-sourced parts with history"}
    g["cost"] = g.d + .5 * g.r.fillna(0)
    g["rel"] = g.groupby("part_id").cost.rank(ascending=False, method="first")
    g["grade"] = (g.groupby("part_id").rel.transform(lambda s: np.floor((s - 1) / max(s.max(), 1) * 3.999))).astype(int)
    parts = g.part_id.unique(); rng = np.random.default_rng(SEED); rng.shuffle(parts)
    tr_p = set(parts[: int(len(parts) * .75)]); tr = g[g.part_id.isin(tr_p)].sort_values("part_id"); te = g[~g.part_id.isin(tr_p)].sort_values("part_id")
    rk = LGBMRanker(n_estimators=150, learning_rate=.05, num_leaves=7, min_child_samples=5, random_state=SEED, verbose=-1, n_jobs=nj()).fit(tr[ALT_F], tr.grade, group=tr.groupby("part_id").size().to_numpy())
    def ndcg(df, score_fn):
        v = []
        for _, d in df.groupby("part_id"):
            if len(d) < 2: continue
            v.append(ndcg_score([d.grade.to_numpy()], [score_fn(d)], k=5))
        return float(np.mean(v))
    m = {"ndcg5": ndcg(te, lambda d: rk.predict(d[ALT_F])), "ndcg5_price_baseline": ndcg(te, lambda d: -d.price_ratio.to_numpy()), "ndcg5_random": ndcg(te, lambda d: rng.random(len(d))), "n_queries_test": int(te.part_id.nunique()), "n_queries_train": len(tr_p)}
    m["gate"] = gate(m["ndcg5"] > m["ndcg5_price_baseline"], "NDCG@5 > rank-by-price baseline")
    gs = g.sort_values("part_id")
    fin = LGBMRanker(n_estimators=150, learning_rate=.05, num_leaves=7, min_child_samples=5, random_state=SEED, verbose=-1, n_jobs=nj()).fit(gs[ALT_F], gs.grade, group=gs.groupby("part_id").size().to_numpy())
    return {"model": fin, "features": ALT_F}, m


# ---------------------------------------------------------------- 12 MRO RUL
MRO_F = ["air_temp_k", "process_temp_k", "rot_speed_rpm", "torque_nm", "tool_wear_min", "vibration_mm_s", "age_days"]


def mro_frame(pid) -> pd.DataFrame:
    a = D.q("select id asset_id, features from mro_assets where pack_id=:p", p=pid)
    f = pd.DataFrame([json.loads(x) if isinstance(x, str) else x for x in a.features]); f.insert(0, "asset_id", a.asset_id)
    return f


def train_mro(pid, out):
    f = mro_frame(pid); lab = D.labels(pid, "mro_rul")
    if f.empty or lab.empty:
        return None, {"skipped": "no assets"}
    f = f.merge(pd.DataFrame({"asset_id": lab.entity_id, "rul": lab.detail.map(lambda d: d["rul_days"])}), on="asset_id")
    rng = np.random.default_rng(SEED); ids = f.asset_id.to_numpy().copy(); rng.shuffle(ids); tr_ids = set(ids[: int(len(ids) * .75)])
    tr, te = f[f.asset_id.isin(tr_ids)], f[~f.asset_id.isin(tr_ids)]
    mdl = lgbm_reg(n=200, leaves=7, mcs=5).fit(tr[MRO_F], np.log1p(tr.rul))
    p = mdl.predict(te[MRO_F]); y = np.log1p(te.rul)
    clf = lgbm_clf(leaves=7, mcs=5, n=120).fit(tr[MRO_F], (tr.rul < 90).astype(int))
    yb = (te.rul < 90).astype(int).to_numpy(); pb = clf.predict_proba(te[MRO_F])[:, 1]
    m = {"rmse_log": float(np.sqrt(np.mean((p - y) ** 2))), "rmse_log_mean_baseline": float(np.sqrt(np.mean((np.log1p(tr.rul).mean() - y) ** 2))), "pr_auc_fail90": float(average_precision_score(yb, pb)) if yb.sum() else None,
         "prevalence": float(yb.mean()), "n_train": int(len(tr)), "n_test": int(len(te)), "benchmark": {"ai4i": eval_ai4i(), "dataco": eval_dataco()}}
    m["reliability"] = reliability(yb, pb)
    m["ece"] = ece(yb, pb)
    m["feature_gain"] = gain_importance(clf, MRO_F)
    m["feature_gain_target"] = "Failure within 90 days"
    m["gate"] = gate(m["rmse_log"] < m["rmse_log_mean_baseline"], "RMSE(log RUL) < mean baseline")
    return {"reg": lgbm_reg(n=200, leaves=7, mcs=5).fit(f[MRO_F], np.log1p(f.rul)), "clf": lgbm_clf(leaves=7, mcs=5, n=120).fit(f[MRO_F], (f.rul < 90).astype(int)), "features": MRO_F}, m


MODELS = {"delay": train_delay, "failure": train_failure, "price": train_price, "demand": train_demand, "sudden": train_sudden, "phantom_inv": train_phantom_inv, "phantom_demand": train_phantom_demand,
          "counterfeit": train_counterfeit, "news": train_news, "composite": train_composite, "alt_ranker": train_alt_ranker, "mro_rul": train_mro}


def data_hash(pid: int) -> str:
    h = hashlib.sha256()
    with session_scope() as s:
        pk = s.get(Pack, pid)
        h.update(json.dumps({"name":pk.name,"seed":pk.seed,"size":pk.size,"manifest":(pk.config or {}).get("manifest_sha256")},sort_keys=True).encode())
    for t in ("orders", "supplier_parts", "inventory_ledger", "demand_history", "parts", "suppliers"):
        h.update(f"{t}:{D.q(f'select count(*) c from {t} where pack_id=:p', p=pid).c[0]}".encode())
    return h.hexdigest()[:16]


def train_all(pid: int, only=None, progress=None) -> dict:
    name = R.pack_name(pid); version = datetime.utcnow().strftime("%Y%m%d%H%M%S%f"); dh = data_hash(pid)
    names = [n for n in MODELS if (not only or only == "all" or n in (only if isinstance(only, (list, tuple)) else [only]))]
    results = {}
    entries = []
    for i, n in enumerate(names):
        if progress: progress(i / len(names), f"training {n}")
        out = R.art_dir(name, n, version)
        try:
            obj, metrics = MODELS[n](pid, out)
        except Exception as e:  # noqa: BLE001
            log.exception("train %s", n); obj, metrics = None, {"error": f"{type(e).__name__}: {e}"}
        metrics.update({"seed": SEED, "trained_on": "synthetic", "pack": name})
        if obj is not None:
            joblib.dump(obj, out / "model.joblib")
        (out / "metrics.json").write_text(json.dumps(metrics, indent=1, default=float))
        entries.append(dict(name=n,version=version,metrics=metrics,data_hash=dh,path=str(out) if obj is not None else ""))
        results[n] = metrics
    R.register_many(pid, entries)
    if progress: progress(1.0, "trained")
    return results


def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument("--pack", required=True); ap.add_argument("--model", default="all")
    a = ap.parse_args(argv)
    from sqlalchemy import select
    with session_scope() as s:
        pid = s.scalar(select(Pack.id).where(Pack.name == a.pack, Pack.status == "active"))
    if not pid:
        raise SystemExit(f"pack '{a.pack}' not loaded; run: python -m simulator.generate --company {a.pack} --load")
    res = train_all(pid, a.model)
    for k, v in res.items():
        g = v.get("gate", {})
        print(f"{k:15s} gate={'PASS' if g.get('passed') else ('SKIP' if 'skipped' in v else 'FAIL')}  " + (v.get("skipped") or v.get("error") or json.dumps({x: round(y, 3) for x, y in v.items() if isinstance(y, float)})[:160]))


if __name__ == "__main__":
    main()
