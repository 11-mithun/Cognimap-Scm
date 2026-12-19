# Appendix A: ARCHITECTURE

## Components
```
Next.js + Leaflet (Vercel) --HTTPS/REST + SSE--> [Cloudflare Quick Tunnel] --> FastAPI (local)
                                                                      |-- SQLite (WAL) via SQLAlchemy
                                                                      |-- Worker process (training, optimiser, retrain)
                                                                      |-- Scheduler (feeds, scoring, live simulator)
                                                                      |-- Ollama (LLM) + FAISS (RAG)
```
- **API process**: async FastAPI, thin routers -> services -> repositories. No CPU-heavy work on the event loop.
- **Worker process**: job queue table in SQLite (`jobs`: id, kind, payload, status, progress, error). Worker polls, runs training/optimisation/pack-swap, writes progress; API streams it via SSE.
- **Scheduler**: APScheduler inside the worker. Jobs: feed ingestion (every FEED_INTERVAL_MINUTES), scoring on new data, alert generation, live simulator tick, snapshot export.
- **Event bus**: services publish typed events to an in-process broadcaster (asyncio queues); `/api/stream` fans out to authorised clients. Events: shipment.moved, risk.updated, alert.created, inventory.flag, job.progress, pack.changed, feed.status.
- **Model registry**: filesystem artifacts + `model_registry` table. API loads active version per pack; hot-reload on `pack.changed` or new version.
- **Provenance**: every row/prediction carries `source_metadata` {source, fetched_at, model_version, pack_id}.

## Frontend state flow
SSE client (single connection) -> event router -> Zustand slices (map, alerts, jobs, pack) + TanStack Query invalidation. Pages subscribe to slices, so one change updates every page. Debounce high-frequency events (shipments) to <= 4 updates/s and batch per animation frame.

## Demo Mode
If `/api/health` fails, frontend loads `/snapshot/<pack>.json` (exported by `python -m export.snapshot`, committed small or uploaded to Vercel static, <= 5 MB, aggregated/sampled) and shows a "Snapshot, not live" badge. Write actions are disabled.

## Resilience
Feed ingestors: timeout, exponential backoff, last-known-good cache, feed-health indicator in UI. Graceful degradation: if LLM is unavailable, copilot shows structured answers from tools only. Doctor check at startup: CPU features, RAM, free VRAM, DB integrity (`PRAGMA integrity_check`), Ollama reachability, model files; selects safe model size and worker count.

## SQLite
`PRAGMA journal_mode=WAL; synchronous=NORMAL; cache_size=10000; temp_store=MEMORY; foreign_keys=ON`. Short transactions; single writer queue for bulk loads; read-only connections for analytics. Logs older than 7 days moved to `archive.db`.

## Repo layout
backend/{app.py,config.py,routers/,services/,models/,database/,ml/,ingest/,optimiser/,simulator/,export/,workers/,tests/} frontend/{app/,components/,hooks/,store/,lib/,animations/,tests/,e2e/} packs/ data/ docs/ prompts/ tools/
