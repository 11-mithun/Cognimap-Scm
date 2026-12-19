# Owner checklist (wrap-up state as of 2026-12-05)

Everything except optional deployment, optional MiniLM+FAISS dense retrieval, and an eventual final India terrain image is **finished and verified** on the owner's laptop (`PROGRESS.md`, `docs/VERIFICATION_LOG.md` pass 12).

## 1. Licence badges of 4 models — DONE (2026-12-04)
Verified live on Sketchfab in Chromium (HTTP 200) and updated in `frontend/public/assets.credits.json` and `docs/ASSETS.md` (and verified on `/credits`):
- **Container** (`Truck Container Pack Low-poly ASIA`): CC Attribution (CC BY 4.0), author `knitro_vedant` (GLB metadata `knitro_builds`).
- **Warehouse** (`Warehouse FBX Model Free`): CC Attribution (CC BY 4.0), author `Nicholas-3D`.
- **Chip** (`AMD Ryzen 5 7600 CPU chip (AM5 socket)`): CC Attribution (CC BY 4.0), author `arsdever` (modified: markings replaced, materials tuned).
- **Engine** (`Turbine | Turbofan Engine | Jet Engine`): CC Attribution (CC BY 4.0), author `blenderbirb`.

## 2. Optional: CARTO basemap key (no-key mode is the owner decision)
- **Default mode (active):** The app runs in **no-key mode** using the darkened OpenStreetMap layer (`DarkOsmLayer` one-shot 2D canvas darkening in `frontend/components/MapView.tsx`) with visible `© OpenStreetMap contributors` attribution. No CARTO key or paid service is required.
- **Optional CARTO override:** If you ever choose to enable CARTO `dark_all` (free tier up to 5M requests/month for non-commercial use at https://carto.com/basemaps/apikey), restrict the key to `localhost` and your Vercel domain, set `NEXT_PUBLIC_CARTO_KEY=<key>` in `frontend/.env.local` (or Vercel Env Vars, never committed), and confirm `"OpenStreetMap contributors, CARTO"` stays visible (`NEXT_PUBLIC_TILE_URL=https://basemaps.cartocdn.com/rastertiles/dark_all/{z}/{x}/{y}.png?key={key}` is the fallback template if needed).

## 3. GLEC v3.3 freighter row — DONE (2026-12-04 to 2026-12-05)
Primary Smart Freight Centre GLEC Framework v3.3 Table 1 (p. 95) and Crosswalk read; `data/policy/carbon_factors.csv` `air` updated to `0.638` kgCO2e/tkm (`0.110` WTT + `0.528` TTW, Including +95km DAF, since `services/routing.py` uses great-circle `k=1.0`), with `0.630` (excl. DAF) and `0.608` (v3.2) kept in the note and guarded by `test_air_factor_and_routing_guard`.

## 4. Real-hardware speed check — DONE (2026-12-04 to 2026-12-05)
Verified on the owner's Windows 11 laptop (`E2E_STRICT=1`, `--workers=1`): `local_verify.sh` 14/14 PASS; Lighthouse `/` perf 95 (FCP 1.2 s, LCP 2.0 s, Speed Index 1.3 s), a11y 100, best-practices 96; `MapView.tsx` optimized so all 7 Playwright specs pass under `E2E_STRICT=1` (`perf-1500` idle 60.0 / zoom_7 51.2 / zoom_9 49.9 / zoom_5 49.2 / pan_loop 59.2 fps, worst 49.2 > 45 floor; `perf.spec` 60.25 fps).

## 5. Optional: go live
Follow `docs/DEPLOY.md` (Vercel for the frontend; your laptop plus a free Cloudflare Quick Tunnel for the backend). Keep the link private: the app shows the synthetic / not-affiliated notice everywhere and is noindex by design.

## 6. Real Ollama model — DONE (2026-12-04)
Installed `Ollama 0.40.21` and pulled `qwen2.5:1.5b` (986 MB). `python -m services.llm_check` prints `OK: qwen2.5:1.5b answered in 2.5s: 'Ready'`. Fixed a real-model bug in `backend/services/copilot.py` (non-dict LLM `args`), added regression test `test_non_dict_args_from_llm_do_not_crash`, and verified both live `/copilot` prompts (`"What are my top risks?"` and `"What if steel rises 15% and Mundra closes?"`).

## 7. Optional (skipped for now): MiniLM + FAISS dense retrieval
TF-IDF retrieval stays the default (`EMBEDDER=tfidf`). If desired later: `pip install -r backend/requirements-dense.txt` (PyTorch + `sentence-transformers`), `cd backend && EMBEDDER=minilm python -m services.embed --check`, then set `EMBEDDER=minilm` in `.env` and verify `GET /api/copilot/status`.

## Future maintenance items
- **DAP 2026:** Still draft on `mod.gov.in` / `egazette.gov.in` as of 2026-12-04; keep monitoring until final notification. (MeitY DVA Gazette `CG-DL-E-24112026-278145` is already read and recorded in `data/policy/compliance_rules.csv`, effective `24 May 2027`.)
- **Dependency hygiene:** `npm audit --omit=dev --audit-level=high` is 0; full `npm audit` has 1 low dev-only finding (`minimatch` 11.0.6-11.0.9 under `@typescript-eslint/typescript-estree`, fix `11.0.10` published 2026-11-30 — eligible from `2026-12-14` under the 14-day rule). Upstream blockers unchanged (`three >= 0.183` vs R3F `THREE.Clock`, `TypeScript 7` vs `typescript-eslint`, `ESLint 10` vs `eslint-plugin-react`).
