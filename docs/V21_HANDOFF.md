# V2.1 continuation — December 19, 2026

This archive extends V2, not a production-certified release. See V2_HANDOFF.md for the previous baseline. Original licensed GLBs, snapshot, noindex, RBAC and JWT guard retained; no new npm packages or paid APIs.

## Completed in this continuation
- Work items can be resolved, reopened and snoozed; server-side owner/pack checks and audited transitions. Cancelled records cannot be reopened. Demo work remains local.
- Admin part-master CSV validates quoted fields, lengths, duplicate SKUs, numeric bounds and row limits; preview does not write; commit inserts atomically and rejects existing SKUs. Only admins can import; other data types and updates are not supported.
- Risk: interactive cost, CO₂e and service estimates, comparison of three assumptions, alert triage via existing audited route. Estimates are illustrative, not validated ML or optimiser predictions.
- Inventory: stock-out probability from an independent normal-demand approximation; no replenishment assumed before the selected horizon.
- Map: geographic disruption radius, affected node list, scenario save, layer presets, bounded local labels. Country outline remains the basemap; state outlines not bundled.
- Shipment tracker: authenticated ID lookup, origin/checkpoint/destination, scheduled ETA, predicted delay and saved watchlist. No external alert delivery or prediction interval. Existing phone tracking stops on unmount.
- Per-workspace quick guides, searchable command navigation, mobile menu, optional sortable/filterable tables, keyboard row selection, error/404 pages.
- Copilot: limited snapshot-based answers with source labels, saved notes, action requests and feedback. No automatic execution; not a full offline LLM.
- Landing: scroll timeline updates progress directly, interpolation of scene color and manifest light/environment levels. GLB posters remain schematic; original framing and assets retained.

## Verification (this continuation only)
- Targeted backend: `cd backend; python -m pytest tests/test_v2_work.py tests/test_v21.py -q` — 7 passed.
- Python compileall passed.
- Standalone TypeScript strict compilation of demo/planning modules and 6 Node assertions passed.
- Changed TS/TSX syntax transpilation checked (see verification log). Not equivalent to full semantic type checking.
- Full pytest attempt exceeded 200 seconds with errors observed before timeout; no final count. Previous V2 dependency failures are recorded in V2_HANDOFF.md.
- npm registry DNS unavailable; frontend install, full tsc, eslint, Vitest, build, Playwright, accessibility, Lighthouse and map FPS not executed. Added offline Playwright regression spec for owner verification.

## Still outstanding
Full cinematic visual QA, literal full-viewport canvas and text/model sync, true rendered GLB posters, India admin-1 geometry, optional PMTiles, complete offline MILP/analytics parity, sourcing carbon/risk wizard constraints, shared multi-user assignment/decision execution and alert delivery, optimistic mutation rollback, validated confidence/calibration curves and global importance, complete raw-key cleanup, full component design kit, screenshots, dependency audit and all hardware/browser gates. No synthetic ML quality evidence was invented. Owner must validate with dependencies installed before claiming release readiness.

## Run locally
From the project root in a Python virtual environment: `pip install -r backend/requirements.txt`, then `python train.py --fast` (or the full default `python train.py`), then `python app.py --with-web --open` after running `npm ci` in frontend. Use generated local credentials. Run `python verify.py` for gates and `E2E_STRICT=1` (set via PowerShell environment syntax on Windows) for strict map performance. See README for prerequisites and full instructions.
