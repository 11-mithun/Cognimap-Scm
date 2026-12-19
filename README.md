# CogniMap-SCM


## V3.0 quick start (Windows / VS Code)

Use Python 3.11+ and **Node 24 LTS, 24.15.0 or newer** (or Node 22.22.2+ in the 22 LTS series). The installed lockfile's test dependencies require these newer patch versions. No paid API, account, or key is needed. Extract into a fresh `cognimap-scm` folder. If upgrading, retain your existing `.env`, SQLite database and model artifacts privately; do not overwrite them with generated demo data.

**Terminal 1 — API (from the project root):**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade -r backend/requirements.txt
python app.py
```

If PowerShell blocks activation, run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` then activate again. First startup prints newly generated account credentials once and seeds a small synthetic pack if none exists. Save the administrator login privately. To train before starting the API, run `python train.py --fast` or `python train.py --company daimler --size large --seed 42` while the API is stopped.

**Terminal 2 — UI (from the project root):**

```powershell
cd frontend
npm ci
npm run dev
```

Open http://localhost:3000 and sign in. API docs: http://localhost:8000/api/docs. After installation `python app.py --with-web --open` is a combined launcher. `python verify.py` runs the local checks; see [V3.0 handoff](docs/V30_HANDOFF.md) for precise verification limits.

### Local Admin Login (Private Repo Only)

- **Email:** `admin@local.test`
- **Password:** `abcdefghijkl`

*(Only for local development in this private repository; on a fresh database, first startup generates random credentials once. To reset: `cd backend && ..\.venv\Scripts\python.exe cli.py bootstrap-admin --email admin@local.test --password <min-12-chars>`.)*

### Switch datasets from any workspace

1. Sign in as `admin@local.test` (or an existing administrator). Open the dataset dropdown in the global header.
2. Choose Daimler, Bosch, Hitachi, L&T, Flex, Valeo or Zoho, size and seed. Confirm and click **Switch / restore & train**. Existing saved versions are listed; leave regeneration unchecked to reuse an archive.
3. The worker snapshots the current workspace, restores a saved version or generates, loads and trains a new one, then updates the revision used by all pages. Training errors or failed quality gates roll back by default. An administrator may explicitly allow quality warnings; hard training errors still roll back. **Retrain active dataset** also supports the warning override.

SQLite remains the only database. This is one active shared workspace, not concurrent company tenancy. Archives beside the database (`<database filename>.versions/`) preserve pack-owned records and model registry references. Keep the database, vault and `backend/ml/artifacts/` together in private backups. Archives contain private records and must not be shared. Regeneration replaces the selected version; retain independent backups of important versions. Stop the API before using the root training CLI. The offline snapshot is separate: regenerate with `python train.py --force` when appropriate. Recovery and model registry tests are included, but simultaneous-user switching and full retraining have not been certified.

### Command map — no API keys

| Basemap | What it shows | Setup |
|---|---|---|
| Offline outline | Bundled Natural Earth land/coastline and local network labels | Default; zero remote tile requests |
| OSM streets | Street names, roads, rail, towns, administrative boundaries, water and buildings where mapped at the appropriate zoom | Click **Street map** or choose **OSM streets · online**. No key; internet required. Light/dark toggle. |
| Local detailed tiles | Your own OSM-derived or otherwise licensed raster map | Put a raster MBTiles file at `data/maps/india.mbtiles` and choose **Local detailed tiles**; the local API serves it directly. |
| Custom | Owner-configured permitted raster XYZ service | Set `NEXT_PUBLIC_TILE_PROVIDER=custom`, `NEXT_PUBLIC_TILE_URL`, and `NEXT_PUBLIC_TILE_ATTRIBUTION` in `frontend/.env.local`; restart frontend. |

The default is still the offline outline to honor the original zero-third-party-request design. To open with OSM streets automatically, create `frontend/.env.local` with `NEXT_PUBLIC_TILE_PROVIDER=osm` and restart Next. The selected basemap persists in browser storage; use the Basemap selector if overriding an earlier choice. No new keys or packages required. OSM public tiles are a best-effort service for light interactive use, with attribution, browser referrer and normal browser caching. Do not bulk download or prefetch from the public tile server: https://operations.osmfoundation.org/policies/tiles/. Online tiles reveal the viewed map area and origin to their provider. If the service refuses tiles, the offline outline remains; retry after checking connectivity, switch back, or self-host.

For an entirely local detailed map, obtain legally redistributable OSM-derived data from https://download.geofabrik.de/asia/india.html (large download) and render it to **raster** MBTiles with a local GIS such as QGIS (Generate XYZ tiles, MBTiles output, suitable local road/building styling and zoom range). Vector `.pbf`/PMTiles archives are not raster MBTiles and cannot be read by this endpoint. Keep OSM attribution; inspect boundary representation before distribution. Alternatively render XYZ PNG tiles to `frontend/public/tiles/{z}/{x}/{y}.png` and set `NEXT_PUBLIC_LOCAL_TILE_URL=/tiles/{z}/{x}/{y}.png`. These large optional datasets are deliberately excluded from the ZIP. For a smaller local state-only overlay, use the existing `tools/prepare_basemap.py` workflow from [V2.2 handoff](docs/V22_HANDOFF.md).

Search any network city, name, code or state; click a result to focus the node. Use **Fit network**, high-risk filtering, transport-mode filtering, collapsible layer presets, disruption radius, route planning, and the map scale. Road background data is distinct from the synthetic logistics network: dashed approximate lanes are not verified driving routes. The router uses best-effort OSRM for road plans and flags approximate results; no live Google traffic, satellite imagery or guaranteed commercial map service is supplied. See [V2.3 handoff](docs/V23_HANDOFF.md) for test results and boundaries.

### Optional GPU command map and network intelligence

The classic map works with the locked core frontend dependencies. To install the optional local MapLibre/PMTiles runtime (internet for installation, no account or API key):

```powershell
python tools/install_vector_map.py
```

Restart Next.js, choose **GPU map** on Command map, and enable **Risk heatmap** if desired. GPU mode visualizes network nodes, lanes, vehicles and routes; use Classic map for full location editing and disruption tools. If the optional runtime cannot load, return to Classic map. The installer pins a separate dependency manifest, creates its lockfile and audits before copying local browser libraries. It is not bundled as node_modules.

For detailed offline vector geography, acquire or generate a legally licensed India PMTiles vector archive separately, place it at `frontend/public/tiles/india.pmtiles`, and adapt `docs/vector-style.example.json` to the archive's actual layer schema. Copy it to `frontend/public/geo/vector-style.json`; select **Local vector style** in GPU mode. Ensure the local server supports byte-range requests (HTTP 206), and add local glyphs/sprites if using text labels or icons. The sample style assumes Protomaps-style layer names; it is not a complete cartographic style. The ZIP does not contain an India-wide detailed map or the optional browser libraries. Preserve source attribution and review boundary representation.

**Route Intelligence** compares the synthetic network by cost, duration, carbon and risk. Set `OSRM_URL` to your own locally running OSRM server for optional real road geometry; without it the existing best-effort road service and labelled approximate fallback remain. Rail, sea and air network edges are modelled, not verified navigation itineraries. **Simulation Studio** traces tier dependencies and open purchase-order exposure. **Decision Lab** proposes constrained reallocation; no actual purchase order is placed. Model Center provides version history and group calibration intervals, not per-prediction guarantees. Copilot can query network exposure and direct planners to simulation.

### Dependencies and verification

`npm ci` installs the existing exact core lockfile, whose project version is now 3.0.0. Python requirements have compatibility bounds and explicit joblib. Optional GPU packages are installed by the separate installer above. Registry access was unavailable during this build; no unverified blanket dependency upgrade or security certification is claimed. Run `npm audit`, `npm run build` and `python verify.py` locally after installing dependencies. See [V3.0 handoff](docs/V30_HANDOFF.md) for what passed and what still requires verification.

The legacy setup and original specification below remain for historical compatibility; where they conflict, use the V3 instructions above.


Supply-chain digital twin and resilience platform for Indian manufacturers (portfolio project, **synthetic data modelled on public information, not affiliated with any company**).

## Quick start
```bash
pip install -r backend/requirements.txt && (cd frontend && npm install)
cd backend
python cli.py bootstrap-admin --email you@example.com            # then sign in
python -m simulator.generate --company daimler --seed 42 --size medium --load
python -m ml.train --pack daimler                                 # trains 12 models, prints gates
python -c "from ml.scoring import score_pack; score_pack(1)"     # risk scores, alerts, cases
uvicorn asgi:app --port 8000                                      # API  (docs at /api/docs in dev)
cd ../frontend && npm run dev                                     # UI on :3000
```
One-off ingest with internet: `python -m ingest.run refine` (geocode seeds, flags >5 km), `airports`, `overpass road S,W,N,E`, `boundaries <geojson-url>`, `feeds`.
Or from the admin page: **global dataset switcher → Switch & train** (generate, load, retrain and re-score in one job). Tests: `cd backend && pytest -q` and `cd frontend && npm test`. See `docs/DEPLOY.md`, `docs/MODEL_CARDS.md`, `docs/DEMO_SCRIPT.md`, `PROGRESS.md` (status, decisions, known gaps).

---

# CogniMap-SCM

**An AI-powered digital twin and multi-tier supply chain resilience platform for Indian manufacturers, with PLI localisation, dual-sourcing optimisation and carbon-aware risk tracking.**

> Historical original specification (main plan + Appendices A-H). Current implementation status is documented in the V3.0 handoff above.
> Data note: all company data is **synthetic, modelled on public information**. It is never presented as real company data. Live feeds (weather, news, prices) are real.

---

## 1. Problem and vision

Indian manufacturers (commercial vehicles, grid equipment, electronics, auto components) depend on multi-tier supplier networks. Visibility usually stops at Tier 1. Delays, price spikes, weather, geopolitics, phantom stock and counterfeit parts surface late, in spreadsheets, after the damage.

CogniMap-SCM is one platform where a planner can:

1. **See** the whole network (plants, warehouses, ports, suppliers Tier 1-3, MRO depots) on a layered India map, with shipments moving live.
2. **Predict** what will go wrong (delay, price variance, stock-outs, anomalies) using models trained on data, not hand-written rules.
3. **Decide** with an optimiser (alternate supplier, split allocation, cost delta per lot) under PLI localisation and indigenous-content constraints.
4. **Trust** the data (phantom inventory, phantom demand, counterfeit risk, traceability).
5. **Act** on alerts, with carbon and cost shown next to every option.

### The "company pack" principle

The engine never changes. A **company pack** (plants, suppliers, parts, lanes, inventory, contracts, config) is loaded into the database. Switching from Bosch to Zoho or Daimler restores a saved workspace or loads a new version, rebuilds the graph, retrains as needed and refreshes every page without a code change.

---

## 2. Target companies (priority order)

| Priority | Company | Pack emphasis |
|---|---|---|
| 1 | Daimler India Commercial Vehicles (DICV), Oragadam, Chennai | Multi-tier auto parts, PLI auto localisation, dual-sourcing, steel/casting price variance, Chennai port dependency |
| 2 | Hitachi Energy India | Copper, electrical steel, insulating oil, long lead times, MRO and spares for installed base, project-based demand |
| 3 | Bosch | Electronics, semiconductor exposure, counterfeit risk, deep-tier traceability |
| 4 | Zoho | IT hardware and data-centre procurement only (software firm, no real manufacturing chain) |
| Later | L&T, Valeo, Flex | Defence/indigenous content and offsets (L&T), reuse of the electronics pack (Valeo, Flex) |

Facility locations come from each company's public website and sustainability reports. They must be re-verified before each pack is finalised.

---

## 3. Data strategy (free, no API keys)

### 3.1 Honest position
Real supplier, inventory and price data from these companies is confidential. This project does **not** claim otherwise. A sanitised sample from a company can be imported through the same pack format.

### 3.2 Three layers

**Layer A: Live public feeds (real, no key)**

| Need | Source | Notes |
|---|---|---|
| Weather and extreme events | Open-Meteo forecast API | No key. Per-node and per-lane sampling. |
| News and geopolitical events | GDELT (DOC/GEO API), public RSS feeds | No key. Tone and theme fields feed the sentiment/event models. |
| Commodity prices | World Bank Pink Sheet (monthly CSV), FRED public CSV endpoints | Steel proxy, aluminium, copper, crude, etc. Check each series' availability. |
| Trade flows by HS code | UN Comtrade public preview, data.gov.in | Rate-limited; cache results. |
| Roads, ports, geometry | OpenStreetMap (Overpass / Nominatim, respect usage policy), Natural Earth | Routes for shipments and lane distance. |
| Carbon factors | CEA India grid emission factor, GLEC Framework / India GHG Program freight factors | Stored in a versioned table with source and year. |
| Policy text | DPIIT/MHI PLI scheme documents, MoD Positive Indigenisation Lists, DAP offset clauses | Parsed into constraint tables. Verify the current version of each. |

**Layer B: Public benchmark datasets (manual download, no key)**

| Dataset | Used for |
|---|---|
| DataCo Smart Supply Chain | Late-delivery prediction pre-training |
| USAID Supply Chain Shipment Pricing | Price/vendor variance modelling |
| AI4I 2020, NASA C-MAPSS | Predictive maintenance for MRO |
| M5 Forecasting (or similar) | Demand forecasting and phantom-demand detection |

These are downloaded by the user into `data/benchmarks/` (Kaggle requires a free account for download; no API key is used by the app). Licences are recorded in `data/LICENSES.md`.

**Layer C: Synthetic company packs (generated, seeded, labelled)**

A simulator produces each pack. Size target: **1,000+ parts, deep tiers (Tier 1-3, plus raw-material origins), hundreds of suppliers, multiple plants and warehouses, MRO depots, ports, dark warehouses**.

The simulator is not a table of constants. It is a stochastic generative process:
- Supplier locations are sampled from real industrial clusters (Chennai-Oragadam, Pune, Aurangabad, Bengaluru, Hosur, Gujarat, etc.) using real coordinates.
- Lead times, prices and failure rates are drawn from fitted distributions, with seasonality, commodity-linked price processes and supplier-specific random effects.
- Demand follows a time-series process with trend, seasonality, promotions/project spikes and noise.
- **Injected, labelled events** (for evaluation only): phantom stock, ghost/duplicate demand, counterfeit-risk suppliers, port shutdown, steel price spike, flood closures, supplier quality drops. Labels are stored separately from the features so models cannot see them.

> Caveat that must appear in the UI and the report: accuracy on injected anomalies measures how well models learn the simulator. Credibility comes from also reporting results on the real benchmark datasets in Layer B.

### 3.3 Pack format

```
packs/<company>/
  pack.yaml            # name, currency, plants, config, constraint refs
  plants.csv  warehouses.csv  ports.csv  mro_depots.csv
  suppliers.csv  supplier_tiers.csv  parts.csv  bom.csv
  lanes.csv  contracts.csv  prices_history.csv
  inventory_ledger.csv  orders.csv  demand_history.csv
  maintenance_assets.csv  compliance.csv
  labels/              # evaluation-only injected event labels
```

`pack.yaml` is validated by a JSON-schema/Pydantic model on import. Invalid packs are rejected with line-level errors.

---

## 4. Modules and features (with detail)

### M1. India Network Map
- Leaflet (open source, no key) with free OSM-based vector/raster tiles.
- **Layers** (toggle, filter, cluster): plants, warehouses, dark warehouses, ports, suppliers by tier (1/2/3), MRO depots, lanes, live shipments, weather overlay, risk heatmap, news pins, disruption zones.
- Node colour = predicted risk; size = criticality (spend x single-source exposure).
- Click a node: side panel with performance, inventory, open orders, risk drivers, alternate suppliers, carbon.
- Lane view: mode, distance, predicted delay, CO2e, current weather along route.
- Pack swap re-places every node using stored coordinates (geocoded once at import, cached).
- **Live shipments**: simulated vehicles move along real OSM route geometries. The ingest endpoint accepts real tracking events (`POST /api/shipments/events`) so real tracking can replace the simulator later.

### M2. Risk Engine (learned, not rule-based)
Risk is produced by trained models and explained with SHAP.

| Risk | Model | Features | Target |
|---|---|---|---|
| Delay | Gradient boosting (LightGBM/XGBoost), optional small MLP | Lane, mode, supplier history, weather along route, port congestion proxy, season, order size | Delay days / late flag |
| Supplier failure/quality | Gradient boosting + calibration | OTIF history, quality rejects, financial proxy, geography, concentration | Failure probability |
| Price variance | Quantile regression / LightGBM + commodity time series | Commodity index lags, FX proxy, contract type, supplier history | Price change distribution per lot |
| Geopolitical/news | Text embeddings (small multilingual sentence model) + classifier on GDELT themes/tone | Event theme, tone, location, recency | Event relevance to node/lane |
| Sudden demand | Demand forecaster (LightGBM / small LSTM-TCN) + residual detector | Order history, project pipeline, seasonality | Forecast and spike flag |

- **Composite part/supplier risk** = a learned model over the above outputs (stacked), and **weights are fitted**, not hand-set. Users can reweight in the UI for scenario analysis, clearly marked as "user override".
- Priority ranking = expected loss (probability x impact in INR) so the list means money, not colour.
- Every score shows **confidence**, top drivers (SHAP), data freshness and model version.

### M3. Sourcing Optimiser
- **Alternate supplier recommender**: candidate generation by capability, location and certification; ranking by a learned suitability model.
- **Lot cost comparison**: for a batch of N units, current vs alternate supplier with price, freight, duty, expected delay cost, carbon cost and risk-adjusted total. Shows the exact increase or saving for that lot.
- **Dual-sourcing and split allocation**: mixed-integer / linear programme (OR-Tools / PuLP) minimising expected cost + risk penalty + carbon under: capacity, MOQ, lead time, **PLI localisation percentage**, indigenous-content thresholds, and single-source caps. The constraint values are read from the pack and policy tables, not hardcoded.
- **Dynamic price variance**: forecast price band per part with realised-vs-forecast tracking.
- **Vendor performance**: OTIF, quality PPM, price variance, responsiveness, trend, and total spend per vendor.
- "What-if" sandbox: close a port, raise steel 15%, lose a supplier, then see re-optimised allocation and delta.

### M4. Inventory Integrity and MRO
- **Phantom inventory**: system stock vs transaction-implied stock. Isolation Forest / autoencoder on ledger sequences (receipts, issues, adjustments, cycle counts) to flag records likely not physically present.
- **Phantom demand**: detect inflated or duplicate demand signals (order spikes without consumption, bullwhip amplification) via residual analysis against the forecast and consumption.
- **Reconciliation workflow**: flagged items go into a case queue with evidence, suggested action, assignment and resolution status (feeds model feedback).
- **MRO balancing**: criticality x lead time x failure rate. Predictive maintenance (AI4I / C-MAPSS-pretrained, fine-tuned on pack assets) estimates remaining useful life; a stock optimiser balances spares across depots (transfer vs buy).

### M5. Compliance and Trust
- **Indigenous content and offsets matrix**: per part and product, domestic value share by tier, checked against PLI and defence indigenous-content thresholds loaded from policy tables. Shows gap and the cheapest way to close it.
- **Deep-tier traceability**: graph (NetworkX, persisted in SQLite) of supplier -> sub-supplier -> raw-material origin; path queries ("which Tier-3 foundry supplies this brake component?").
- **Counterfeit component risk**: graph neural-style or gradient-boosted classifier over supplier features, broker/distributor hops, price anomalies and certification gaps. Flags high-risk paths and shows the evidence.
- Audit trail of every compliance decision.

### M6. Sustainability and AI Copilot
- **Carbon per lane, supplier and lot**: distance x load x mode factor (versioned factors with source), plus grid factor for supplier manufacturing where known. Carbon-aware option appears in every sourcing comparison.
- **Copilot**: a local small LLM (quantised GGUF via llama-cpp-python, 1-3B class, optional partial GPU offload) with retrieval over the database and model explanations. It answers "Why is part X red?" and "What if Chennai port closes?" by **calling backend tools** (the optimiser, risk API) rather than inventing numbers. Every answer cites its data source and timestamp. Low confidence triggers a clarification question.

### M7. Alerts, Notifications and Analytics
- Automated insights: when a model's risk crosses a learned or user-configured threshold, an alert is created with cause, impact in INR and suggested action.
- Channels: in-app notification centre, live toast, email digest (local SMTP/optional), no paid services.
- **Analytics**: customisable dashboards (drag/resize widgets, saved per user), new chart types (Sankey for flow, network graph, calendar heatmap, waterfall for cost delta, risk radar, cumulative savings), and a "how it improved" view comparing baseline vs platform recommendations over time.

---

## 5. Architecture

```
Next.js (App Router)  <--REST + SSE-->  FastAPI (async, modular)  -->  SQLite (WAL)
  Zustand, GSAP + Lenis                  services / ml / jobs     SQLAlchemy ORM
  MapLibre, charts                        APScheduler workers      model registry (files)
                                          Live feed ingestors      FAISS (copilot RAG)
```

- **Backend**: Python, **FastAPI + Uvicorn** (routers: `auth`, `network`, `risk`, `sourcing`, `inventory`, `compliance`, `carbon`, `copilot`, `admin`, `stream`). Chosen for native async I/O (many concurrent live-feed and SSE connections), Pydantic validation on every input (security and correctness), auto-generated OpenAPI docs, and better throughput than Flask on a laptop. Live push uses **Server-Sent Events**. CPU-heavy work (training, optimisation) runs in a separate worker process, never on the request loop.
- **Database**: SQLite with `PRAGMA journal_mode=WAL; synchronous=NORMAL; cache_size=10000; temp_store=MEMORY`. SQLAlchemy ORM only; parameterised queries everywhere; indexes on FK and time columns; old logs archived to `archive.db`.
- **Jobs**: scheduler pulls live feeds on intervals, scores models on new data, writes alerts, emits SSE events. Heavy training runs offline via CLI (`python -m ml.train --pack daimler`).
- **Model registry**: versioned artifacts (ONNX where possible) with metrics, training data hash and pack ID. Retraining after a pack swap is triggered from the admin page and runs as a background job with progress streamed to the UI.
- **Provenance**: every record and prediction stores `source_metadata` (source, fetched_at, model_version, pack_id).

### 5.1 Live updates across pages
Single SSE channel `/api/stream`. Server emits typed events (`shipment.moved`, `risk.updated`, `alert.created`, `pack.changed`, `inventory.flag`). The frontend event bus updates the **Zustand store** and TanStack Query cache, so a change on one page appears on every other page without refresh.

### 5.2 Pack swap pipeline
1. Admin uploads or selects a pack, and the system validates the schema.
2. Transaction: archive current pack, clear tenant tables, import new pack, geocode and cache coordinates.
3. Rebuild graph, features and indexes.
4. Fine-tune or retrain models (background job, progress over SSE).
5. Emit `pack.changed`, so every client reloads its map and state.
Rollback restores the archived pack if any step fails.

---

## 6. Security

| Area | Measure |
|---|---|
| AuthN | Argon2id password hashing, short-lived JWT access + rotating refresh tokens in HttpOnly, Secure, SameSite cookies |
| AuthZ | Role-based access (Admin, Planner, Analyst, Viewer, Auditor), enforced server-side on every route and on SSE streams |
| Injection | SQLAlchemy ORM and bound parameters only; Pydantic input validation; no string-built SQL |
| XSS / CSRF | Output escaping, strict CSP, CSRF tokens for cookie-auth mutations |
| Rate limiting | SlowAPI (or equivalent) per IP and per user; stricter on auth, copilot and admin endpoints |
| Uploads | Size and type limits, schema validation, no execution of uploaded content, isolated temp dir |
| Secrets | `.env` only, `.env.example` committed, nothing in the repo |
| Headers/transport | HSTS, X-Content-Type-Options, frame-ancestors, CORS allow-list |
| Audit | Append-only audit log of logins, pack swaps, role changes, compliance decisions |
| PII | Redaction before storing/vectorising copilot conversations |
| Dependencies | Pinned versions, `pip-audit` and `npm audit` in CI |

Security is tested (see section 9), not just listed.

---

## 7. Frontend

### 7.1 Stack
Next.js (App Router, Server Components where useful), TypeScript, Tailwind CSS, shadcn/ui plus 21st.dev-style components, CSS animations for UI motion (Framer Motion removed 2026-11-15), GSAP + Lenis for scroll-driven landing scenes (lazy-loaded after idle, skipped for reduced motion), Zustand (persisted global state), TanStack Query, Leaflet driven imperatively (see Appendix E), a charting library (ECharts or visx) plus d3 for custom charts, Three.js / React Three Fiber **only** for GLB models you supply (lazy loaded). No plain HTML pages.

### 7.2 Pages
1. Landing (cinematic, public)
2. Login / role-aware onboarding
3. Control Tower (map + KPIs + live feed)
4. Network Explorer (layers, filters, node detail)
5. Risk Centre (rankings, drivers, scenario weights)
6. Sourcing Studio (alternates, lot cost comparison, split optimiser, what-if)
7. Inventory Integrity (phantom stock/demand cases, reconciliation)
8. MRO Planner
9. Compliance Matrix (PLI, indigenous content, offsets, traceability graph, counterfeit flags)
10. Carbon
11. Analytics Studio (custom dashboards)
12. Copilot
13. Alerts and Notifications
14. Admin (packs, models, users, audit, system health)

### 7.3 Design system
- Dark-first, professional, restrained RGB-accent theme (cyan/violet/amber for status, never random flashy colours). Light theme optional.
- Glass/gradient surfaces only where they aid hierarchy.
- Typography: a clear display font for headings and a tabular-figure font for numbers; consistent scale.
- Micro-interactions: hover states, number tick-ups, skeleton reveals, map fly-to, optimistic updates. Animate only GPU-friendly properties (transform, opacity). `prefers-reduced-motion` respected.
- Streaming UX for AI output (incremental, show tool calls), no blocking spinners.
- Understandability: every metric has a plain-language tooltip, "Why?" drill-down, and an empty/loading/error state.

### 7.4 Landing page: scene-by-scene storyboard
Scroll-driven, each scene reveals on scroll with Lenis smoothing. Video/image assets and GLB models are supplied by you (or generated/free-licensed); placeholders are used until then.

1. **Opening shot**: dark India map at night, supply lines flicker into life. Title and one-line promise.
2. **The Blind Spot**: a shipment halts; a single red node pulses; text: "Visibility ends at Tier 1."
3. **Before**: spreadsheets, emails, late-night calls (image montage); a counter of hours lost.
4. **The Awakening**: the map lights Tier 2 and Tier 3, lines draw outward, the network assembles.
5. **Sense**: weather, news and port feeds stream in, with live signals on map.
6. **Predict**: risk glows grow on nodes, with a model confidence panel.
7. **Decide**: split-allocation animation, with a lot-cost delta card.
8. **Trust**: phantom stock "ghost" fades from a shelf; counterfeit path highlighted.
9. **Timeline**: "Before / Today / With CogniMap" horizontal timeline showing how the process changes.
10. **Pack swap demo**: the map re-forms from Daimler to Hitachi.
11. **Proof and security**: metrics, model cards, security summary.
12. **Call to action**: enter control tower / book a walkthrough.

The landing page is the final-phase polish item; it is designed now but built last.

### 7.5 Frontend performance
Route-level code splitting, dynamic imports for the map, charts and 3D, image/video lazy loading and poster frames, virtualised tables, debounced SSE-to-UI updates, map layers loaded on demand with vector tiles/GeoJSON clustering, Web Workers for heavy client-side calculations. Targets: LCP under 2.5s on landing, 60fps scroll, no main-thread blocking above 50ms on dashboards.

---

## 8. ML pipeline and hardware plan (ASUS A17 gaming laptop)

- **Training**: classic ML (LightGBM/XGBoost, Isolation Forest, sklearn) trains on CPU in minutes. Small deep models (MLP, TCN/LSTM, autoencoder) in PyTorch use the GPU lightly with small batches. Heavy fine-tuning can optionally use free Colab/Kaggle notebooks.
- **Inference**: models exported to ONNX Runtime (CPU) where possible. Predictions are batched and cached; recomputed only when inputs change.
- **Copilot**: quantised GGUF 1-3B model, CPU with optional partial GPU offload, lazy loaded on first use and unloaded when idle. A "Doctor" check at startup verifies CPU features, RAM, free VRAM and DB integrity, then picks a safe model size.
- **Thermal and power**: bounded worker counts, scheduled heavy jobs, resource guardrails (CPU time, memory, disk quota), and a "low-power mode" setting.
- **MLOps**: data validation (Pandera/Great Expectations-style checks), reproducible seeds, experiment tracking in SQLite, evaluation reports saved per model version, drift monitoring that triggers retrain suggestions.
- **Metrics reported**: delay (MAE, calibration, late-flag PR-AUC), price (pinball loss, coverage), anomalies (precision/recall on injected labels and on benchmark datasets), forecast (WAPE), optimiser (cost and risk vs baseline policies), copilot (tool-call accuracy and groundedness checks).

---

## 9. Testing strategy

| Layer | Tests |
|---|---|
| Backend unit | pytest for services, validators, optimiser constraints (with property-based tests, Hypothesis) |
| API | Contract tests for every route, including role matrix (each role vs each endpoint) |
| ML | Data schema checks, leakage tests, metric thresholds as gates, reproducibility tests |
| Optimiser | Known-answer cases; constraint satisfaction checked on every solution |
| Security | Injection attempts (SQLi, XSS, path traversal), auth bypass and token tests, rate-limit tests, dependency audit |
| Frontend | Component tests (Vitest + Testing Library), Playwright end-to-end (login, map, pack swap, live update across pages) |
| Performance | Lighthouse CI, API load tests (Locust/k6), SQLite query plan checks |
| Accessibility | axe checks, keyboard navigation |
| Pack swap | Round-trip test: load Daimler, swap to Hitachi, assert map, graph, models and pages all reflect the new pack |

CI (GitHub Actions) runs linting, tests, audits and builds on every push.

---

## 10. Repository structure

```
cognimap-scm/
  backend/
    app.py  config.py
    routes/  services/  agents/  models/  database/  utils/
    ml/            # features, train, evaluate, export, registry
    ingest/        # open_meteo, gdelt, worldbank, comtrade, osm
    optimiser/     # sourcing, allocation, mro
    simulator/     # pack generator, event injector, shipment simulator
    tests/
  frontend/
    app/  components/  hooks/  store/  animations/  lib/
    tests/  e2e/
  packs/           # company packs (generated + imported)
  data/            # benchmarks, policy tables, LICENSES.md
  docs/            # architecture, model cards, API, security
  .env.example
  README.md
```

---

## 11. Roadmap

| Phase | Weeks | Deliverables |
|---|---|---|
| 0. Foundations | 1 | Repo, schema, DB layer, pack format and validator, CI |
| 1. Data | 2-3 | Simulator, Daimler pack (1000+ parts, Tier 1-3), live ingestors, benchmark loaders |
| 2. Backend core | 4 | Auth, RBAC, rate limiting, SSE, admin pack-swap |
| 3. Models v1 | 5-6 | Delay, price, anomaly, demand models with evaluation reports |
| 4. Map and risk UI | 7 | Control Tower, Network Explorer, Risk Centre |
| 5. Optimiser and inventory | 8-9 | Sourcing Studio, phantom stock/demand, MRO |
| 6. Compliance, carbon, copilot | 10-11 | Matrix, traceability graph, carbon, copilot |
| 7. Packs 2-4 | 12 | Hitachi, Bosch, Zoho packs; pack-swap test |
| 8. Landing and polish | 13-14 | Cinematic landing page, analytics studio, performance and security hardening |
| 9. Docs and demo | 15 | Case study, model cards, demo video, one-page recruiter summary |

If time is short, Phases 0-5 with Daimler and Hitachi make a strong, honest deliverable; the rest remains roadmap.

---

## 12. Risks and mitigations

| Risk | Mitigation |
|---|---|
| Synthetic data looks fake or circular | Label clearly, fit distributions from public benchmarks, report on real datasets too |
| Free API limits or outages | Caching, backoff, last-known-good fallback, feed-health indicator |
| Scope too large | Phase gates; Daimler and Hitachi first |
| SQLite concurrency | WAL, short transactions, single-writer job queue |
| Laptop overheating | Batch jobs, bounded workers, low-power mode, offline training |
| Misreading policy rules (PLI, defence) | Policy tables sourced from official documents with version and date, flagged for human review |
| Company facility data errors | Verify every location against official sources before finalising |

---

## 13. Decisions (locked)

### 13.1 Hosting
- **Frontend**: Next.js on **Vercel free tier** (deployed by the owner).
- **Backend, SQLite, ML and the copilot run locally.** Vercel's serverless functions have an ephemeral filesystem and short execution limits, so they cannot host SQLite, long-lived SSE streams, schedulers, model training or a local LLM.
- **Reaching the local backend from the Vercel site**: a free Cloudflare Quick Tunnel (no paid plan) exposes `localhost:8000` over HTTPS while the laptop is on. CORS is locked to the Vercel domain.
- **Demo Mode (important)**: when the backend is unreachable, the deployed frontend falls back to a **pre-exported snapshot** of the last session (map, risk, charts) with a visible "snapshot, not live" badge, so recruiters can still explore it when the laptop is off. Snapshots are generated by the backend (`python -m export.snapshot`), not hand-written.

### 13.2 Copilot (local, free, no keys)
- A pre-trained small open model runs locally through **Ollama** (default) or llama-cpp-python (embedded fallback). Candidates: Qwen2.5 1.5B-3B or Llama 3.2 3B in 4-bit quantised form. Check each model's licence before use.
- **It is not trained from scratch.** Training an LLM from scratch on this data is neither feasible nor useful. Instead:
  1. **RAG** over the pack (FAISS + a small local embedding model, e.g. a MiniLM-class sentence model) so answers reflect the current pack. TF-IDF is the default encoder (no download); MiniLM + FAISS is an option (`EMBEDDER=minilm`, see docs/ML_SPEC.md and docs/OWNER_CHECKLIST.md).
  2. **Tool calling** into the real risk, optimiser and carbon APIs, so numbers come from the trained models, not from the LLM.
  3. Optional **LoRA fine-tune** (free Colab) on synthetic Q&A generated from the pack, to teach tool-call format and domain wording, not facts.
- Pack swap automatically rebuilds the vector index.
- If you later want a hosted model, it plugs in behind the same interface (not required).

### 13.3 Accounts and keys
No API keys are required for the app. Optional free accounts used only for manual downloads: Kaggle (benchmark datasets), Hugging Face (model weights; some models need accepting a licence). Ollama needs no account.

### 13.4 Licence (view-only, all rights reserved)
- The repo is public to **view**, but is **not open source**. `LICENSE` will state: Copyright (c) the author, all rights reserved; viewing permitted; copying, modification, redistribution and commercial or non-commercial use are not permitted without written permission.
- Limits to be aware of: if hosted on GitHub, GitHub's terms let users fork a public repo and view it, which a licence cannot technically stop. The licence only makes unauthorised reuse a violation.
- Third-party material keeps its own licences: Python/npm dependencies (check they are compatible with a proprietary project; avoid strong copyleft such as GPL/AGPL in shipped code), benchmark datasets (**do not redistribute them in the repo**, link to the source instead), GLB/video/image assets (record licence and attribution in `Appendix H (ASSETS)`), and model weights.
- This is not legal advice; confirm with a lawyer if the project becomes commercial.

### 13.5 Landing page assets
- GLB models are optional and lazy loaded. Fallback for any missing asset is a video or image from you, or a code-drawn scene (SVG/canvas).
- Wishlist (priority order), each compressed (Draco/meshopt) to roughly 5 MB or less: commercial truck, cargo container, container ship, warehouse or factory exterior, power transformer (Hitachi scene), circuit board or chip (Bosch scene), engine or gearbox (MRO scene), India globe or map relief.
- Free sources to check (with licence and attribution): Sketchfab (filter to downloadable CC models), Poly Pizza, Kenney assets. For video and photos: Pexels and Pixabay.

---

## 14. Quick start (will be finalised in Phase 0)

```bash
# backend
python -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements.txt
cp .env.example .env
python -m simulator.generate --company daimler --seed 42
python -m ml.train --pack daimler
uvicorn backend.app:app --reload --port 8000

# frontend
cd frontend && npm install && npm run dev
```

---

# APPENDICES (detailed specifications)
The build chat splits these into `docs/<NAME>.md` in Phase 0 so later phases read only what they need.

### V2.1 continuation
See [V2.1 handoff](docs/V21_HANDOFF.md) for newly implemented workflows, the part-master CSV format, offline planning assumptions, and remaining verification gates. The project remains a synthetic portfolio demo; all saved requests are reviewable records, not external purchase orders or sent alerts.

### V2.2 cinematic and planning update
See [V2.2 handoff](docs/V22_HANDOFF.md). The landing supports Lite mode and reduced motion; the Sourcing studio includes an offline quote planning lab. Retrain with `python train.py --force` to populate supported calibration evidence. Optional state-boundary preparation is documented in the handoff. No paid services or API keys have been added. Browser and GPU verification remains outstanding.
