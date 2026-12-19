# PHASE PROMPTS (run one per "next")
Common tail for every phase: "Follow CONTEXT.md protocol. Run tests. Update PROGRESS.md. Reply in <= 10 lines."

## Phase 0: Foundations
Docs: ARCHITECTURE, DATA_SPEC (schema), SECURITY_TESTING. Build: repo scaffold per layout; backend FastAPI app factory, config (pydantic-settings), SQLAlchemy models for ALL tables in DATA_SPEC section 5, Alembic or create_all migration script, SQLite pragmas, Doctor check, job queue table, logging with request ids; pack.yaml + CSV Pydantic validators; frontend Next.js TS + Tailwind + shadcn init, ESLint, Vitest; CI workflow; Makefile/scripts (`make dev`, `make test`). Acceptance: `pytest` and `npm test` pass, `/api/health` works, DB created with WAL.

## Phase 1: Data simulator + ingestors
Docs: DATA_SPEC, MAP_SPEC (sections 6, 8). Also build `ingest.infra` (roads, rail, airports, ports, boundaries -> data/infra, R-Tree). Build `simulator.generate` CLI (`--company --seed --size small|medium|large --load`), daimler pack first (hitachi/bosch/zoho config stubs share the same engine via company config YAML, not code forks), all stochastic processes + injected labelled events + manifest.json; live-mode simulator tick; ingestors for Open-Meteo, GDELT, World Bank CSV, Comtrade preview, OSM route cache with caching/backoff; benchmark loaders that degrade gracefully. Acceptance: same seed => same sha256 manifest; large daimler pack generates and loads; FK integrity test; generated data is gitignored; zip tool stays < 25 MB.

## Phase 2: Backend core
Docs: API_SPEC, SECURITY_TESTING, ARCHITECTURE. Build auth (Argon2id, JWT cookies, refresh rotation, lockout), RBAC deps, rate limiting, CSP/security headers, SSE broker with role filtering, worker process + scheduler, admin pack generate/load/swap with rollback and job progress, audit log, CLI admin bootstrap. Acceptance: role x endpoint matrix test; injection/XSS tests; pack swap round-trip (small) emits pack.changed.

## Phase 3: Models v1
Docs: ML_SPEC. Build feature pipelines, training CLI, ONNX export, registry, evaluation reports (synthetic + benchmark), SHAP storage, drift monitor, scoring job writing `risk_scores` and alerts. Models: delay, supplier failure, price quantile, demand, phantom inventory, phantom demand, counterfeit, news relevance, composite, alt-supplier ranker, MRO RUL. Acceptance: each model beats its baseline (report numbers), leakage tests pass, CPU training within laptop limits (MAX_WORKERS).

## Phase 4: Map + risk UI
Docs: FRONTEND_SPEC, MAP_SPEC, API_SPEC. Build app shell, auth flow, Zustand + SSE client + TanStack Query, design tokens, the Leaflet command map per MAP_SPEC (layers, boundary overlay, Geoman editing, add/drag/edit vehicles, side panel, multimodal routing, /track phone page), control tower, risk centre. Acceptance: change on one page reflects on another via SSE (Playwright), map holds 60 fps with 1500 nodes + 200 moving trucks, Lighthouse perf budget met.

## Phase 5: Optimiser + inventory + MRO
Docs: ML_SPEC (optimiser, MRO), FRONTEND_SPEC. Build sourcing services (alternates, lot compare, split optimiser with PLI/indigenous constraints from data, scenario engine, vendor scorecards, spend, price forecast), inventory case workflow, MRO balancer, and their pages. Acceptance: every optimiser solution re-verified against constraints; known-answer tests.

## Phase 6: Compliance + carbon + copilot
Docs: ML_SPEC (copilot), FRONTEND_SPEC. Build compliance matrix + policy tables loader, traceability graph + counterfeit view, carbon service + page, Ollama copilot with tools, RAG (FAISS/MiniLM), semantic cache, streaming UI, injection defences. Acceptance: copilot answers cite tool outputs; works with LLM offline (structured fallback).

## Phase 7: Remaining packs + swap
Build hitachi, bosch, zoho company configs (+ later lnt, valeo, flex), retrain on swap, E2E swap test: daimler -> hitachi -> bosch -> zoho, all pages and models adapt, map re-places all nodes. Zoho = IT hardware procurement only.

## Phase 8: Landing + analytics + hardening
Docs: FRONTEND_SPEC, ASSETS. Build cinematic landing (12 scenes, assets via manifest with fallbacks), analytics studio (custom dashboards, new charts), Demo Mode snapshot, performance and security hardening, accessibility pass.

## Phase 9: Docs + demo
Model cards, API docs, architecture diagrams, case-study write-up, 3-minute demo script, one-page recruiter summary, Vercel + Cloudflare tunnel deploy guide, final `make_zip`.
