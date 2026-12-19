"""Generate docs/MODEL_CARDS.md from the model registry of the active pack.  python tools/model_cards.py"""
import json, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "backend"))
import database
from sqlalchemy import select
from models.tables import ModelRegistry, Pack
CARDS = {
 "delay": ("Late-delivery regression + calibrated late classifier (LightGBM)", "Received orders; features: lane/mode/distance, lead time, qty vs capacity, weather index, port congestion, supplier history computed strictly from orders received before the order date.", "Time split (train first 75% by order date)."),
 "failure": ("Supplier failure within 90 days (calibrated LightGBM)", "Per-supplier snapshots (15-day cadence): OTIF/delay/reject windows and trends, financial proxy, sole-source share, certificates, broker flag.", "Time split with a 90-day label gap."),
 "price": ("4-week price-change quantiles P10/P50/P90 (LightGBM, conformalised)", "Commodity lags/volatility, price lags, contract type, season.", "Time split; interval widened by a calibration-set conformity score."),
 "demand": ("Weekly demand forecast (scale-normalised LightGBM)", "Lags, rolling means, seasonality, per-part scale.", "Time split; compared with naive, 4-week mean and seasonal-naive."),
 "sudden": ("Sudden-demand spike classifier", "Residual z-score vs EWMA forecast, order/demand ratios.", "Time split."),
 "phantom_inv": ("Phantom-inventory detector (IsolationForest + MLP autoencoder, rank-averaged)", "Ledger adjustment rate, issue-to-demand ratio, zero-movement streak, balance drift, count variance.", "Unsupervised; evaluated on injected labels."),
 "phantom_demand": ("Phantom-demand / duplicate-order detector (IsolationForest + autoencoder)", "Order-to-demand ratios (28-day), duplicate-order count, bullwhip ratio.", "Unsupervised; evaluated on injected labels."),
 "counterfeit": ("Counterfeit-risk classifier (LightGBM, graph + price-gap features)", "Broker flag/hops, certificates, price gap vs peers, centrality, financial proxy.", "5-fold out-of-fold evaluation."),
 "news": ("News relevance (TF-IDF + tone, logistic) and severity (ridge)", "Headline text and tone.", "Time split. MiniLM embeddings are a drop-in when weights are available offline."),
 "composite": ("Composite expected-loss regressor (LightGBM stacked on out-of-fold failure probability)", "Supplier snapshot features + criticality-weighted spend.", "Time split; target = realised simulated loss in next 90 days using editable impact parameters."),
 "alt_ranker": ("Alternate-supplier ranker (LightGBM LambdaRank)", "Price ratio, lead time, capacity ratio, distance, certificates, financial proxy, localisation, broker flag.", "Part-grouped split; relevance graded from realised delay/reject outcomes."),
 "mro_rul": ("Remaining useful life (log-RUL regressor) + 90-day failure classifier", "AI4I-style sensor features, asset age.", "Asset-level split; AI4I/DataCo benchmark metrics reported when files are present."),
}
def main():
    database.init_engine(sys.argv[1] if len(sys.argv) > 1 else None)
    out = ["# Model cards", "", "All models are trained on **synthetic** data (modelled on public information) with simulator-injected, labelled events. Metrics show the pipeline learns the injected structure and beats naive baselines; they are **not** claims about real-world accuracy. Real-benchmark results (AI4I, DataCo) appear only when the files are downloaded to `data/benchmarks/`.", ""]
    with database.session_scope() as s:
        pk = s.scalar(select(Pack).where(Pack.status == "active")); out.append(f"Pack: **{pk.name}** (size {pk.size}, seed {pk.seed}).\n")
        for m in s.scalars(select(ModelRegistry).where(ModelRegistry.pack_id == pk.id, ModelRegistry.status == "active").order_by(ModelRegistry.name)):
            t, data, split = CARDS.get(m.name, (m.name, "", ""))
            mt = m.metrics or {}; g = mt.get("gate", {})
            out += [f"## {m.name} — {t}", f"- **Data/features:** {data}", f"- **Validation:** {split}", f"- **Version:** {m.version} · data hash `{m.data_hash}`"]
            if mt.get("skipped") or mt.get("error"): out.append(f"- **Status:** {mt.get('skipped') or mt.get('error')}")
            else:
                out.append(f"- **Gate:** {'PASS' if g.get('passed') else 'FAIL'} — {g.get('rule')}")
                nums = {k: round(v, 4) for k, v in mt.items() if isinstance(v, float)}
                out.append("- **Metrics:** " + ", ".join(f"`{k}` {v}" for k, v in nums.items()))
                for k, v in mt.items():
                    if isinstance(v, dict) and k not in ("gate", "benchmark"): out.append(f"- **{k}:** " + ", ".join(f"{a} {round(b, 4)}" for a, b in v.items() if isinstance(b, float)))
                if mt.get("benchmark"): out.append("- **Benchmarks:** " + json.dumps(mt["benchmark"]))
            out += ["- **Limitations:** synthetic training data; thresholds/impact rates are editable assumptions in `data/policy/`; SHAP explains the model, not causality.", ""]
    pathlib.Path(__file__).resolve().parent.parent.joinpath("docs", "MODEL_CARDS.md").write_text("\n".join(out))
    print("wrote docs/MODEL_CARDS.md")
main()
