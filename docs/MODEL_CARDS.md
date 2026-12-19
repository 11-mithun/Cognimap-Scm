# Model cards

All models are trained on **synthetic** data (modelled on public information) with simulator-injected, labelled events. Metrics show the pipeline learns the injected structure and beats naive baselines; they are **not** claims about real-world accuracy. Real-benchmark results (AI4I, DataCo) appear only when the files are downloaded to `data/benchmarks/`.

Pack: **daimler** (size large, seed 42).

## alt_ranker — Alternate-supplier ranker (LightGBM LambdaRank)
- **Data/features:** Price ratio, lead time, capacity ratio, distance, certificates, financial proxy, localisation, broker flag.
- **Validation:** Part-grouped split; relevance graded from realised delay/reject outcomes.
- **Version:** 20261219105102471808 · data hash `69342107dfc79865`
- **Gate:** PASS — NDCG@5 > rank-by-price baseline
- **Metrics:** `ndcg5` 0.9087, `ndcg5_price_baseline` 0.7985, `ndcg5_random` 0.8127
- **Limitations:** synthetic training data; thresholds/impact rates are editable assumptions in `data/policy/`; SHAP explains the model, not causality.

## composite — Composite expected-loss regressor (LightGBM stacked on out-of-fold failure probability)
- **Data/features:** Supplier snapshot features + criticality-weighted spend.
- **Validation:** Time split; target = realised simulated loss in next 90 days using editable impact parameters.
- **Version:** 20261219105102471808 · data hash `69342107dfc79865`
- **Gate:** PASS — rank correlation with realised loss > spend-only baseline
- **Metrics:** `spearman` 0.918, `spearman_spend_baseline` 0.8757, `mae_log` 0.6136
- **Limitations:** synthetic training data; thresholds/impact rates are editable assumptions in `data/policy/`; SHAP explains the model, not causality.

## counterfeit — Counterfeit-risk classifier (LightGBM, graph + price-gap features)
- **Data/features:** Broker flag/hops, certificates, price gap vs peers, centrality, financial proxy.
- **Validation:** 5-fold out-of-fold evaluation.
- **Version:** 20261219105102471808 · data hash `69342107dfc79865`
- **Gate:** PASS — OOF PR-AUC > broker-flag baseline
- **Metrics:** `pr_auc_oof` 0.8094, `pr_auc_broker_baseline` 0.2211, `prevalence` 0.0233, `auc_oof` 0.9767, `threshold_f1` 0.5797
- **Limitations:** synthetic training data; thresholds/impact rates are editable assumptions in `data/policy/`; SHAP explains the model, not causality.

## delay — Late-delivery regression + calibrated late classifier (LightGBM)
- **Data/features:** Received orders; features: lane/mode/distance, lead time, qty vs capacity, weather index, port congestion, supplier history computed strictly from orders received before the order date.
- **Validation:** Time split (train first 75% by order date).
- **Version:** 20261219105102471808 · data hash `69342107dfc79865`
- **Gate:** PASS — MAE < lane-mean baseline and PR-AUC > prevalence
- **Metrics:** `mae` 1.1031, `mae_lane_baseline` 1.8783, `mae_global_baseline` 2.3666, `pr_auc_late` 0.8328, `pr_auc_baseline_prevalence` 0.3109, `brier` 0.1145, `ece` 0.0165
- **Limitations:** synthetic training data; thresholds/impact rates are editable assumptions in `data/policy/`; SHAP explains the model, not causality.

## demand — Weekly demand forecast (scale-normalised LightGBM)
- **Data/features:** Lags, rolling means, seasonality, per-part scale.
- **Validation:** Time split; compared with naive, 4-week mean and seasonal-naive.
- **Version:** 20261219105102471808 · data hash `69342107dfc79865`
- **Gate:** PASS — WAPE < best naive baseline (lag1 / 4-week mean / seasonal-naive)
- **Metrics:** `wape` 0.141
- **wape_baselines:** naive_lag1 0.1799, mean4 0.1517, seasonal_naive_52 0.1834
- **Limitations:** synthetic training data; thresholds/impact rates are editable assumptions in `data/policy/`; SHAP explains the model, not causality.

## failure — Supplier failure within 90 days (calibrated LightGBM)
- **Data/features:** Per-supplier snapshots (15-day cadence): OTIF/delay/reject windows and trends, financial proxy, sole-source share, certificates, broker flag.
- **Validation:** Time split with a 90-day label gap.
- **Version:** 20261219105102471808 · data hash `69342107dfc79865`
- **Gate:** PASS — PR-AUC >= logistic baseline (within 5%)
- **Metrics:** `pr_auc` 0.2115, `pr_auc_logistic_baseline` 0.1142, `prevalence` 0.0124, `auc` 0.7368, `brier` 0.0112, `ece` 0.0068
- **Limitations:** synthetic training data; thresholds/impact rates are editable assumptions in `data/policy/`; SHAP explains the model, not causality.

## mro_rul — Remaining useful life (log-RUL regressor) + 90-day failure classifier
- **Data/features:** AI4I-style sensor features, asset age.
- **Validation:** Asset-level split; AI4I/DataCo benchmark metrics reported when files are present.
- **Version:** 20261219105102471808 · data hash `69342107dfc79865`
- **Gate:** PASS — RMSE(log RUL) < mean baseline
- **Metrics:** `rmse_log` 0.5209, `rmse_log_mean_baseline` 1.1846, `pr_auc_fail90` 0.8891, `prevalence` 0.1538, `ece` 0.0677
- **Benchmarks:** {"ai4i": {"available": false, "message": "Download AI4I 2020 to C:\\Users\\ASUS TUF\\Downloads\\cognimap-scm-v3.0-full\\cognimap-scm\\data\\benchmarks\\ai4i2020.csv (UCI / Kaggle, free account) to enable real-benchmark results."}, "dataco": {"available": false, "message": "Download DataCo Smart Supply Chain to C:\\Users\\ASUS TUF\\Downloads\\cognimap-scm-v3.0-full\\cognimap-scm\\data\\benchmarks\\DataCoSupplyChainDataset.csv (Kaggle, free account) to enable real-benchmark late-delivery results."}}
- **Limitations:** synthetic training data; thresholds/impact rates are editable assumptions in `data/policy/`; SHAP explains the model, not causality.

## news — News relevance (TF-IDF + tone, logistic) and severity (ridge)
- **Data/features:** Headline text and tone.
- **Validation:** Time split. MiniLM embeddings are a drop-in when weights are available offline.
- **Version:** 20261219105102471808 · data hash `69342107dfc79865`
- **Gate:** PASS — AUC > tone-only baseline
- **Metrics:** `auc` 1.0, `auc_tone_baseline` 0.9333
- **Limitations:** synthetic training data; thresholds/impact rates are editable assumptions in `data/policy/`; SHAP explains the model, not causality.

## phantom_demand — Phantom-demand / duplicate-order detector (IsolationForest + autoencoder)
- **Data/features:** Order-to-demand ratios (28-day), duplicate-order count, bullwhip ratio.
- **Validation:** Unsupervised; evaluated on injected labels.
- **Version:** 20261219105102471808 · data hash `69342107dfc79865`
- **Gate:** PASS — precision@k >= 1.5x base rate on injected ghost/duplicate labels
- **Metrics:** `prevalence` 0.05, `precision_at_k` 0.8667, `recall_at_2k` 1.0, `auc` 0.9979
- **Limitations:** synthetic training data; thresholds/impact rates are editable assumptions in `data/policy/`; SHAP explains the model, not causality.

## phantom_inv — Phantom-inventory detector (IsolationForest + MLP autoencoder, rank-averaged)
- **Data/features:** Ledger adjustment rate, issue-to-demand ratio, zero-movement streak, balance drift, count variance.
- **Validation:** Unsupervised; evaluated on injected labels.
- **Version:** 20261219105102471808 · data hash `69342107dfc79865`
- **Gate:** PASS — precision@k >= 1.5x base rate on injected phantom_stock labels
- **Metrics:** `prevalence` 0.04, `precision_at_k` 0.3333, `recall_at_2k` 0.5, `auc` 0.9336
- **Limitations:** synthetic training data; thresholds/impact rates are editable assumptions in `data/policy/`; SHAP explains the model, not causality.

## price — 4-week price-change quantiles P10/P50/P90 (LightGBM, conformalised)
- **Data/features:** Commodity lags/volatility, price lags, contract type, season.
- **Validation:** Time split; interval widened by a calibration-set conformity score.
- **Version:** 20261219105102471808 · data hash `69342107dfc79865`
- **Gate:** PASS — p50 pinball < unconditional baseline and 80% interval coverage within 65-93%
- **Metrics:** `pinball_p50` 0.0076, `pinball_p50_baseline` 0.0102, `pinball_p10` 0.0039, `pinball_p90` 0.0035, `conformal_adjustment` 0.0102, `coverage_80` 0.8808
- **Limitations:** synthetic training data; thresholds/impact rates are editable assumptions in `data/policy/`; SHAP explains the model, not causality.

## sudden — Sudden-demand spike classifier
- **Data/features:** Residual z-score vs EWMA forecast, order/demand ratios.
- **Validation:** Time split.
- **Version:** 20261219105102471808 · data hash `69342107dfc79865`
- **Gate:** PASS — PR-AUC >= |z| baseline (within 10%)
- **Metrics:** `pr_auc` 0.3332, `pr_auc_abs_z_baseline` 0.3025, `prevalence` 0.0047, `ece` 0.0038
- **Limitations:** synthetic training data; thresholds/impact rates are editable assumptions in `data/policy/`; SHAP explains the model, not causality.
