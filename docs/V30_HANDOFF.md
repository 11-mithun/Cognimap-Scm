# V3.0 handoff — 2026-12-19

## Implemented

- SQLite version vault, pack-owned table restoration, interrupted-operation recovery, saved dataset listing, strict training gates by default with an explicit warning override. Users and global job/audit records stay separate from pack-owned rows. Model files remain on disk; keep them with the database and vault. Not a multi-tenant database or a fully isolated staged activation system.
- Optional local MapLibre/PMTiles runtime installer, GPU map with clusters and risk heatmap, custom vector style example, and classic Leaflet fallback. Detailed maps, fonts, sprites and routing graphs are optional local downloads, not bundled. Classic map retains the editing and disruption overlays. The sample vector style needs adaptation to actual source layers and is not a full street-label style.
- Directed multimodal network route comparison with transfers, risk and emissions, plus approximate-to-road-route cache upgrade and configurable OSRM URL. Synthetic network estimates are not verified road, rail, sea or air navigation. No local routing engine or India extract is shipped.
- Simulation Studio estimates tier propagation and open PO exposure on the selected synthetic network. Deterministic scenario calculations, not discrete-event or Monte Carlo forecasting. Decision Lab proposes constrained supplier allocation; approval creates a work item, not an actual purchase order.
- Atomic model registry publication, historical versions and Wilson calibration-group intervals, not individual predictive intervals or real-world validation. Existing model algorithms and SHAP evidence retained. Drift monitoring and independently validated model intervals remain future work.
- Request IDs, indexes, error handling, retry/cache fixes, network-aware Copilot, additional landing micro-reveals and adaptive UI. Full accessibility, visual, frame-rate, performance and concurrent switching benchmarks not run. Existing architecture retained; no PostgreSQL.

## Verification and dependencies

- Targeted pytest: 26 passed, 1 skipped (missing slowapi). Includes vault recovery and work records, routing and PO reallocation, tier propagation, atomic registry, group intervals and previous workflow regression tests.
- TypeScript/TSX transpile syntax: 76 files, zero diagnostics. This is not full typechecking or browser verification. Python compilation passed for backend and new scripts.
- npm registry access timed out; core lockfile retained except project version, no global dependency upgrade claimed. Optional MapLibre GL 5.13.0 and PMTiles 4.4.1 installer added; installation and npm audit must pass on the target machine. It is not verified in this sandbox. Python compatibility bounds and explicit joblib updated; full dependency reinstall, pip audit, complete pytest, full ML training, production build, Playwright, Lighthouse and GPU benchmarks were not completed. Missing slowapi/apscheduler and unsupported local Node patch version limit local verification. Original laptop runtime faults may still require stack traces.
- The ZIP excludes node_modules, virtual environments, private SQLite archives, trained model artifacts, credentials and large maps. Install from the manifests using README instructions. No paid services, accounts or keys are required for the core local workflow. Optional public data services have availability/usage limits.
