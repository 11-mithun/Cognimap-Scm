# Appendix C: ML_SPEC
All scores come from trained models. Training CLI: `python -m ml.train --pack <name> [--model all|delay|price|...]`. Artifacts in `backend/ml/artifacts/<pack>/<model>/<version>/` (ONNX where supported) + registry row (metrics, data hash, seed). Inference: ONNX Runtime CPU, batched, cached, recomputed on input change.

| Model | Algorithm | Key features | Target | Eval + gate |
|---|---|---|---|---|
| Delay | LightGBM (+ small MLP ensemble) | lane, mode, supplier history, weather along route, port congestion, season, qty | delay days, late flag | MAE, PR-AUC, calibration. Gate: beat naive mean/lane baseline |
| Supplier failure | LightGBM + isotonic calibration | OTIF trend, rejects, concentration, geo, financial proxy | failure prob (90d) | PR-AUC, Brier. Gate: beat logistic baseline |
| Price variance | LightGBM quantile (p10/p50/p90) | commodity lags, contract type, supplier effect, season | price change per lot | pinball loss, interval coverage ~80% |
| Demand forecast | LightGBM global model; optional TCN | lags, calendar, project flags | demand per part-week | WAPE. Gate: beat seasonal-naive |
| Sudden demand | residual z-score on forecast + classifier | forecast residuals, order bursts, news topic | spike flag | PR-AUC on injected + M5 |
| Phantom inventory | Isolation Forest + autoencoder on ledger sequences | adjustment rate, balance drift, count variance, velocity | phantom flag | precision@k, recall on injected labels |
| Phantom demand | forecast residual + duplicate/near-duplicate detection (embedding or key similarity) | order vs consumption, bullwhip ratio | ghost demand flag | precision@k |
| Counterfeit risk | Gradient boosting on supplier + graph features (hops via brokers, price gap, cert gaps, centrality) | graph features from NetworkX | counterfeit risk prob | PR-AUC, evidence list via SHAP |
| News/geo relevance | MiniLM embeddings + logistic/GBM head | GDELT tone/themes/location, text | relevance to node/lane, severity | AUC vs labelled events |
| Composite risk | stacked model over the above + criticality | model outputs, spend, single-source flag | expected loss (INR) | rank correlation with realised loss in simulation |
| Alt-supplier suitability | LightGBM ranker (LambdaRank) | capability match, distance, price gap, cert, capacity, risk | rank | NDCG@5 |
| MRO RUL | GBM / small LSTM pre-trained on AI4I + C-MAPSS, fine-tuned on pack | sensor-like features | remaining life / failure prob | RMSE, PR-AUC |

## Rules
- Splits are time-based (no leakage); labels live only in `labels/`; leakage tests in CI.
- Report two result sets: (a) synthetic injected-event accuracy (labelled as simulator-based), (b) real benchmark performance. Show both in the UI model cards.
- Explainability: SHAP top drivers stored in `risk_scores.drivers`.
- Uncertainty: quantile or calibrated probabilities; confidence shown everywhere.
- Drift: PSI/KS monitor on live features; suggest retrain when exceeded.
- User reweighting of composite risk is a labelled override, never saved as the model.

## Optimiser (not ML, uses model outputs)
OR-Tools CP-SAT/MIP or PuLP. Minimise expected landed cost + risk penalty (expected loss from risk model) + carbon cost, subject to capacity, MOQ, lead-time, single-source cap, PLI localisation % and indigenous-content thresholds read from `compliance_rules`/pack. Every solution is re-verified against constraints before display. Scenario engine re-solves after shocks (port closure, price spike, supplier loss) and returns delta vs baseline.
Lot comparison: landed cost = price x qty + freight + duty + expected delay cost + carbon cost; show absolute and % change vs current supplier.

## MRO balancing
Criticality x lead time x failure probability (from RUL) => target stock per depot (newsvendor / service-level optimisation); transfer-vs-buy decision with cost and carbon.

## Copilot
Ollama (default `qwen2.5:1.5b`), tool-calling over: get_risk, explain_risk(SHAP), compare_suppliers, run_scenario, list_alerts, trace_part, carbon_of_lane. RAG: FAISS over pack metadata + docs, MiniLM embeddings (via sentence-transformers, no account). Implemented as an option (pass 11): TF-IDF stays the default (no download); `EMBEDDER=minilm`, or `auto` when the weights are already cached, switches retrieval to MiniLM + FAISS (`services/embed.py`, extras in `requirements-dense.txt`) with automatic fallback to TF-IDF; `python -m services.embed --check` verifies it and `/copilot/status` reports the encoder. The LLM never produces numbers itself; it cites tool outputs with source + timestamp. Semantic cache (similarity > 0.95). Low confidence => clarifying question. Optional LoRA fine-tune (Colab) on synthetic tool-call Q&A.

## Performance on laptop
Training bounded by MAX_WORKERS; LightGBM `n_jobs` capped; torch batch sizes small; offline heavy training; LLM lazy-loaded and unloaded when idle; `LOW_POWER_MODE` disables background retraining and reduces feed polling.
