# CONTEXT (read this first; ~1.5k tokens). Project: CogniMap-SCM
Digital-twin + multi-tier supply-chain resilience platform for Indian manufacturers. Engine is company-agnostic; a swappable **company pack** (synthetic, seeded) holds plants/suppliers/parts/lanes/etc.
Priority packs: daimler (DICV Oragadam) > hitachi > bosch > zoho (IT hardware only). Later: lnt, valeo, flex.

## Hard rules
- Free only. No API keys, no paid services. Optional free accounts only for manual downloads.
- No hardcoded business values, no rule-based scoring: risk/delay/price/anomaly/demand come from trained models on data. Policy thresholds (PLI, indigenous content) come from data tables in the pack/policy files.
- No static data: everything flows DB -> API -> SSE -> Zustand/TanStack cache. A change on one page shows on all.
- Data is NEVER committed. `python -m simulator.generate --company X --seed N --size large` creates it on demand into `packs/` (gitignored). Repo zip must stay < 25 MB (`python tools/make_zip.py [--with-assets]` enforces; assets in frontend/public/models and /img are small, optimised).
- Synthetic data is always labelled "modelled on public information". Never claim it is real.
- Scope: personal portfolio; link shared only privately. Always show the not-affiliated/synthetic notice, /credits, noindex. Licence: all rights reserved. Keep LICENSE. Record every asset licence in docs/ASSETS.md.

## Stack
Backend: Python 3.11+, FastAPI+Uvicorn, SQLAlchemy 2 + SQLite (WAL), Pydantic v2, SlowAPI, argon2-cffi, PyJWT, APScheduler, LightGBM/XGBoost/sklearn/PyTorch (light), ONNX Runtime, OR-Tools/PuLP, NetworkX, SHAP, FAISS, sentence-transformers (all-MiniLM-L6-v2), Ollama (qwen2.5:1.5b default; llama3.2:3b optional).
Frontend: Next.js 16 (App Router, TypeScript 6.0, Turbopack) + React 19, Tailwind 4.3 (CSS-first: `@theme` and v3-parity base rules in app/globals.css, no tailwind.config; a `leading-*` class now beats responsive `text-*` line-heights so add `md:leading-*` explicitly, and gradients carry `/srgb` to match v3), shadcn/ui + 21st.dev-style components, GSAP+Lenis (landing; lazy client island, Framer Motion removed 2026-11-15), self-hosted Inter (no Google Fonts), Zustand 5, TanStack Query, lucide-react 1.x icons, plain Leaflet driven imperatively (react-leaflet was never used by MapView and was removed 2026-11-18; CARTO dark tiles when NEXT_PUBLIC_CARTO_KEY is set, else darkened OSM tiles; Geoman editing, markercluster; see docs/MAP_SPEC.md), ECharts 6 (v5 palette + top legend pinned in components/ui.tsx Chart; ECharts 6 changed the default theme and its bundled v5 theme file is UMD and not importable under the package exports map), R3F 9/drei 10 on three 0.182 only for GLB (lazy; optional per-asset `envIntensity` in assets.manifest.json adds a procedural studio environment for metal-heavy models; three >= 0.183 stays blocked while R3F 9.8.2 still creates THREE.Clock, the R3F 10 canary does not: wait for 10 stable plus drei). Lint = ESLint 9 flat config (`next lint` no longer exists); ESLint 10 is blocked by eslint-plugin-react's peer range and TypeScript stays on 6.0.x because typescript-eslint requires <6.1 (TS 7 unsupported). No plain HTML pages.
3D viewers (landing only): components/ModelViewer.tsx frames each GLB with lib/fit.ts (camera distance solved from the model's rotation envelope, the canvas aspect and a 6-26 degree orbit band; tested in tests/fit.test.ts); optional per-asset `envIntensity` and `lightScale` in assets.manifest.json (lib/look.ts, tests/look.test.ts; chip lightScale 0.7); the react-hooks/immutability lint rule requires `useThree((s) => s.get)` to reach the camera inside effects.
Hosting: frontend on Vercel (free); backend local + free Cloudflare Quick Tunnel; Demo Mode = backend-exported snapshot when backend offline.
Hardware: ASUS gaming laptop (limited GPU). Batch jobs, bounded workers, ONNX CPU inference, lazy-load LLM, low-power mode.

## Layout
backend/{app.py,routers,services,models,database,ml,ingest,optimiser,simulator,export,tests} frontend/{app,components,hooks,store,lib,animations,tests,e2e} packs/(gitignored) data/(gitignored benchmarks) docs/ prompts/ tools/

## Live feeds (no key)
Open-Meteo, GDELT, World Bank Pink Sheet CSV, UN Comtrade public preview, OSM Overpass/Nominatim via backend proxy (1 req/s, cache), OSRM public server (throttled, cached, optional local regional extract), OurAirports CSV, DataMeet boundaries, searoute, CEA grid factor + GLEC/India GHG freight factors (versioned table).
Benchmarks (manual download into data/benchmarks, never committed): DataCo, USAID Shipment Pricing, AI4I 2020, NASA C-MAPSS, M5.

## Roles
admin, planner, analyst, viewer, auditor. Enforce server-side on every route and SSE.

## Working protocol (token-saving)
1. Read this file + PROGRESS.md only. Open docs/<file> for the current phase only.
2. Write files directly; do not echo file contents back; no long explanations.
3. Small, tested increments. Run tests/lint after each step. Fix before moving on.
4. End each phase with <=10 lines: done / failing / next. Update PROGRESS.md.
5. Ask the user only when blocked or when a decision changes the architecture.
Docs map: MAP_SPEC (all map/truck/routing work), ARCHITECTURE, DATA_SPEC, ML_SPEC, API_SPEC, FRONTEND_SPEC, SECURITY_TESTING, ASSETS, OWNER_CHECKLIST = steps only the owner can do, ANTIGRAVITY_PROMPT = prompt for an agent IDE on the owner's laptop (all in docs/).
