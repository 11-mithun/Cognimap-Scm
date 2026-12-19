# Prompt for Antigravity (or any agent IDE on the owner's laptop)

Paste everything below the line into the agent after opening this folder in it. Updated 2026-12-06; the shorter chat version is docs/NEXT_PROMPT.md.

---

You are my senior full-stack + ML engineer. Continue CogniMap-SCM in this folder: a supply-chain digital twin for Indian manufacturers (portfolio project; synthetic data modelled on public information; free-only stack; never claim the data is real or that the app is affiliated with any company). State as of 2026-12-06; use the real current date for dated notes.

BASELINE & SETUP
- Read `CONTEXT.md`, `PROGRESS.md` and `docs/OWNER_CHECKLIST.md`. Do not read `docs/VERIFICATION_LOG.md` whole (64+ KB): grep it for the item you work on.
- Check `.gitignore` and `tools/make_zip.py` so `node_modules`, `.next`, `packs`, `data/cache`, databases, model binaries, and `.env*` secrets are never committed or zipped.
- Environment: Python 3.11/3.12, Node >= 22.12. On Windows, bash scripts (`tools/local_verify.sh`, Playwright helpers) run cleanly via Git Bash (with Windows paths normalized via `cygpath -m`) or WSL2.
- Confirm baseline gates only when changing code/deps/policy (skip if only notes change):
  - Backend (`backend/`): `ruff check .` clean, `python -m pytest -q` (`102 passed, 1 skipped` — only the optional `faiss-cpu` test skips unless `requirements-dense.txt` is installed; run with `APP_ENV`, `DATABASE_URL`, `RATE_ENABLED`, `CORS_ORIGINS`, `ARTIFACTS_DIR` unset, and on Windows add `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 -p pytest_asyncio -p anyio` if an unrelated global `web3` plugin breaks collection).
  - Frontend (`frontend/`): `npm audit --omit=dev --audit-level=high` (`0`; full `npm audit` has 1 low dev-only `minimatch` finding whose `11.0.10` fix from 2026-11-30 clears the 14-day rule on 2026-12-14), `npx tsc --noEmit`, `npm run lint`, `npm test` (`31` tests), `npx next build`, and 7/7 Playwright specs (`E2E_STRICT=1 --workers=1`).

WHAT IS ALREADY DONE & LOCKED IN (PASS 12, 2026-12-04 to 2026-12-06)
1. **Map (owner decision: no-key mode):** No CARTO key, no paid services. The darkened OpenStreetMap layer (`© OpenStreetMap contributors`) is the default via `DarkOsmLayer` one-shot 2D-canvas tile darkening in `frontend/components/MapView.tsx` (zero per-frame CSS shader), paired with a single `L.canvas({ padding: 0.5 })` renderer, `animate: false` on `markerClusterGroup`, and idle-stopped/viewport-culled/50 ms-throttled `step()` truck interpolation. Real-hardware Playwright (`E2E_STRICT=1`, `--workers=1`): `perf.spec` 60.5 fps (`157` trucks), `perf-1500` idle 60.0 / zoom_7 49.2 / zoom_9 51.9 / zoom_5 52.6 / pan_loop 60.0 fps (`worst_fps: 49.2` > 45 strict floor, `TRUCK_ANCHOR` `max_px: 0`), `a11y` 0 violations across 14 pages, `sync` 3/3. Lighthouse (`/`): perf 95, a11y 100, best-practices 96.
2. **Air factor & carbon/policy data:** Confirmed GLEC v3.3 freighter >1500 km `0.638` kgCO2e/tkm (`0.110` WTT + `0.528` TTW, Including +95km DAF) because `backend/services/routing.py` uses great-circle `k=1.0` for air and `backend/services/carbon.py` adds no DAF. Guarded by `test_air_factor_and_routing_guard` (`backend/tests/test_pipeline.py`; `# if you add a +95 km uplift, switch to 0.630`). `docs/DATA_SPEC.md` documents the generator's `1.28` detour across all modes including air (do NOT change the generator). MeitY Gazette `CG-DL-E-24112026-278145` (effective 24 May 2027) is recorded in `data/policy/compliance_rules.csv` row 6; DAP 2026 remained a draft on 2026-12-04.
3. **Licences, ingest, Ollama & snapshot:** All 4 remaining Sketchfab pages verified `CC BY 4.0` live (`assets.credits.json`, `docs/ASSETS.md`, `/credits`). `data/seeds/locations.csv` fixed (`ingest.run refine`: 52 refined, 4 flagged_for_review, 0 failed). `Ollama 0.40.21` + `qwen2.5:1.5b` verified (`services.llm_check` + live `/copilot`, including fix for non-dict LLM `args` in `backend/services/copilot.py`). Regenerated `daimler` large pack (`seed 42`, `manifest=ae30f730dbb4`, 12/12 gates), `frontend/public/demo-snapshot.json` (327 endpoints, 2.04 MB), and `docs/MODEL_CARDS.md`.

REMAINING OPTIONAL / FUTURE WORK (DO ONLY WHEN I ASK)
- **Dependency hygiene:** `npm audit` first; bump `minimatch` (`11.0.10`, eligible 2026-12-14) and review 14-day-eligible patches. Keep `three` 0.182, TypeScript < 7, and ESLint 9 until upstream peers (`R3F 10` / `typescript-eslint` / `eslint-plugin-react`) stabilize.
- **Policy check:** Check `mod.gov.in` / `egazette.gov.in` for final DAP 2026 notification; if finalized, update `data/policy/compliance_rules.csv`, regenerate pack (`daimler` seed 42), snapshot, model cards, and re-run all gates.
- **Optional upgrades / deployment:** Dense retrieval (`EMBEDDER=minilm`, skipped for now), final India terrain image (when I send it), or Vercel + Cloudflare Quick Tunnel deployment (`docs/DEPLOY.md`; keep darkened OSM no-key default, `noindex`, and synthetic/not-affiliated notices).
- **Packaging:** `python tools/make_zip.py --with-assets` (< 25 MB, excludes `.env*`/DB/model weights/artifacts), then update `PROGRESS.md`, `docs/VERIFICATION_LOG.md`, `docs/NEXT_PROMPT.md`, and `docs/ANTIGRAVITY_PROMPT.md`.

## V2 continuation (2026-12-19)
Start with `docs/V2_HANDOFF.md` and the new verification-log entry. Install the locked dependencies, run `python verify.py`, and fix semantic TypeScript/lint/runtime failures before undertaking remaining feature work. Treat all pre-V2 browser and FPS results as historical. Preserve original licences, free-only mode and server RBAC.
