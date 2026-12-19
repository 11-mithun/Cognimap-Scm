# V2 handoff — December 19, 2026

This is an upgraded **source archive**, not a release certified against all original acceptance gates. Original functionality, GLBs, licence notices, security checks, synthetic snapshot and dependency lockfile are retained. No API keys or paid services added.

| Area | Delivered | Remaining / verification needed |
|---|---|---|
| P1 | One lazy R3F viewer for seven scenes, GSAP/Lenis scroll progress, per-scene colors, rotation/scale transitions, rail, demand rendering, responsive layout, schematic WebP fallback | Desktop canvas occupies right side rather than literal full viewport; exact text/model reveal synchronisation, interpolated 3D light presets, particles, true GLB poster renders, WebGL visual and hardware QA not verified |
| P2 | Root launch/train/verify, optional frontend start, generated local credentials, empty-pack seeding, model-artifact reuse, scoring/export/model cards and nonzero quality-gate result | Real full launch/training, subprocess lifecycle on Windows, end-to-end resumability and dependency installation need owner validation |
| P3 | Pack/user-scoped `work_items` table, audited save/undo, roles, local demo work, queue reviews, stress test, inventory planning, quote requests, BoM screening, carbon comparison, maintenance, import review, map route save, Copilot follow-up, work drawer and command navigation | Shared work table chosen rather than separate tables. No execution of external actions, no full workflow status/assignment engine, import commit, tracking subscription, alert delivery, guided tour, comprehensive offline optimisation/analytics/Copilot parity or map disruption tool. Demo scenario currently records inputs, not full quantified predictions; inventory is deterministic, not stock-out probability. No optimistic UI or cross-user workflow SSE. |
| P4 | Model Center from real registry, readable names/metrics, no fabricated accuracy, legacy serialized driver fix, top three score contribution sentences | No invented calibration curves, confidence intervals or missing global feature importance; these need additional validated ML output. Legacy raw JSON and snake_case remain in some older expert views. |
| P5 | Bundled Natural Earth admin-0 outlines, OSM opt-in, custom provider, referrer fix, demo route estimates | Admin-1 states, PMTiles, local city/port label overlay, DevTools network proof and 45-fps target not verified. The existing data overlays remain in place. |
| P6 | Shared card treatment, drawer, mobile adjustments and workflow panels | Complete shared UI kit, responsive/browser QA, OG/error pages, screenshots, full test and performance gates not finished. |

## Verification
- `python -m compileall -q backend app.py train.py verify.py` and CLI help passed.
- `cd backend; python -m pytest tests/test_v2_work.py -q`: 2 passed.
- Existing full suite: 69 passed, 1 skipped, 1 failed, 32 errors (missing ONNX runtime / SlowAPI). APScheduler and Ruff also unavailable in this environment.
- Frontend offline npm installation failed because lockfile tarballs were uncached; registry DNS was unavailable. Global TypeScript transpile reported zero syntax diagnostics on changed TS files; this does not establish semantic typing, lint, build or runtime correctness. No browser QA or contact sheets generated.

## Owner checks
1. Install dependencies in a fresh virtual environment and compatible Node version, then run `python verify.py`.
2. Run `python train.py --force`, then `python app.py --with-web --open`; test planner/analyst/viewer permissions and offline local records.
3. Verify the map network log contains no third-party tiles by default; run strict map performance and Lighthouse on the owner laptop.
4. Use the outstanding items above as the next development checklist, not the historical pre-V2 verification results.
