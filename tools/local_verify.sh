#!/usr/bin/env bash
# Local verification of everything the build sandbox could not check (needs internet + a browser). Run from the repo root:  bash tools/local_verify.sh
# Output: a pass/fail summary and verify_report.txt. Safe to re-run. Uses ports 8000 and 3000.
set -u
unset APP_ENV DATABASE_URL RATE_ENABLED CORS_ORIGINS ARTIFACTS_DIR
for c in python pip node npm; do command -v "$c" >/dev/null 2>&1 || { echo "MISSING: $c. Python: activate a virtualenv first (python3 -m venv .venv && source .venv/bin/activate). Node 22+: https://nodejs.org"; exit 1; }; done
R="$PWD/verify_report.txt"; : > "$R"; say(){ echo "$*" | tee -a "$R"; }
TMPD=$(cygpath -m "${TMPDIR:-/tmp}" 2>/dev/null || printf '%s' "${TMPDIR:-/tmp}")
API=""; WEB=""
stop_pid(){ local p="${1:-}"; [ -z "$p" ] && return 0; if [ -r "/proc/$p/winpid" ] && command -v taskkill >/dev/null 2>&1; then taskkill //F //T //PID "$(cat "/proc/$p/winpid")" >/dev/null 2>&1 || true; fi; kill "$p" 2>/dev/null || true; }
cleanup(){ stop_pid "$WEB"; stop_pid "$API"; }
trap cleanup EXIT
wait_http(){ python -c "import sys,time,urllib.request;u=sys.argv[1];end=time.time()+30
while time.time()<end:
 try:
  with urllib.request.urlopen(u,timeout=2) as r:
   if r.status<500: sys.exit(0)
 except Exception: time.sleep(0.5)
sys.exit(1)" "$1"; }
PASS=0; FAIL=0; ok(){ say "PASS  $*"; PASS=$((PASS+1)); }; bad(){ say "FAIL  $*"; FAIL=$((FAIL+1)); }
say "=== local verify $(date -u +%Y-%m-%dT%H:%M:%SZ) | $(uname -sr) | $(python -V 2>&1) | node $(node -v)"
cd backend
pip install -q -r requirements.txt && ok "backend deps" || bad "backend deps"
python -m pytest -q tests/test_pipeline.py tests/test_api.py > "$TMPD/t1.log" 2>&1 && ok "backend tests (pipeline+api)" || bad "backend tests (pipeline+api): see $TMPD/t1.log"
python -m pytest -q tests/test_ingest_swap.py > "$TMPD/t2.log" 2>&1 && ok "backend tests (ingest+swap)" || bad "backend tests (ingest+swap): see $TMPD/t2.log"
python -m pytest -q tests/test_copilot_ollama.py tests/test_embed.py tests/test_llm_check.py tests/test_config_guard.py > "$TMPD/t3.log" 2>&1 && ok "backend tests (copilot protocol + dense retrieval + llm check + config guard)" || bad "backend tests (copilot/embed/llm check): see $TMPD/t3.log"
PW=$(cygpath -m "$PWD" 2>/dev/null || printf '%s' "$PWD")
export APP_ENV=development
export DATABASE_URL="sqlite:///$PW/verify.db"
export RATE_ENABLED=false
export CORS_ORIGINS=http://localhost:3000
export ARTIFACTS_DIR="$PW/ml/artifacts_verify"
rm -f verify.db*; python cli.py create-user --email e2e@local.test --role planner --password e2e-long-password-1 >/dev/null
python -m simulator.generate --company daimler --seed 42 --size large --load > "$TMPD/gen.log" 2>&1 && ok "large pack generate+load" || bad "large pack: see $TMPD/gen.log"
python -m ml.train --pack daimler > "$TMPD/train.log" 2>&1 && ok "model training (see $TMPD/train.log for gates)" || bad "training: see $TMPD/train.log"
python -c "from ml.scoring import score_pack; print(score_pack(1))" > "$TMPD/score.log" 2>&1 && ok "scoring" || bad "scoring: see $TMPD/score.log"
say "--- live feeds (internet): each should report ok in the Admin page too"
python -m ingest.run refine   >> "$R" 2>&1 && ok "ingest refine (Nominatim geocode, flags >5 km)" || bad "ingest refine"
python -m ingest.run airports >> "$R" 2>&1 && ok "ingest airports (OurAirports)" || bad "ingest airports"
python -m ingest.run feeds    >> "$R" 2>&1 && ok "ingest feeds (Open-Meteo, GDELT, World Bank, Comtrade)" || bad "ingest feeds"
python -m uvicorn asgi:app --port 8000 > "$TMPD/api.log" 2>&1 & API=$!
wait_http "http://localhost:8000/api/health" || bad "backend startup: see $TMPD/api.log"
cd ../frontend; npm install --silent && npx tsc --noEmit && npm run lint --silent && npm test --silent && ok "frontend typecheck/lint/unit" || bad "frontend checks"
NEXT_PUBLIC_API_URL=http://localhost:8000 npx next build > "$TMPD/nb.log" 2>&1 && ok "frontend build" || bad "frontend build: see $TMPD/nb.log"
NEXT_PUBLIC_API_URL=http://localhost:8000 npx next start -p 3000 > "$TMPD/web.log" 2>&1 & WEB=$!
wait_http "http://localhost:3000/" || bad "frontend startup: see $TMPD/web.log"
npx playwright install chromium > /dev/null 2>&1 && ok "playwright browser installed" || bad "playwright browser install"
E2E_EMAIL=e2e@local.test E2E_PASSWORD=e2e-long-password-1 npx playwright test e2e/perf.spec.ts e2e/perf-1500.spec.ts e2e/sync.spec.ts e2e/a11y.spec.ts --workers=1 --reporter=line > "$TMPD/e2e.log" 2>&1 && ok "browser e2e + map performance" || bad "browser e2e: see $TMPD/e2e.log"
grep -hE "visible_interactive_elements|STRESS_RESULT|TRUCK_ANCHOR" "$TMPD/e2e.log" >> "$R"
npx --yes lighthouse http://localhost:3000/ --only-categories=performance,accessibility,best-practices --chrome-flags="--headless" --output=json --output-path="$TMPD/lh.json" --quiet > /dev/null 2>&1 && python -c "import json,sys;c=json.load(open(sys.argv[1]))['categories'];print({k:round(v['score']*100) for k,v in c.items()})" "$TMPD/lh.json" | tee -a "$R" || say "lighthouse skipped/failed"
say "--- optional self-checks (INFO only: they need Ollama running / the dense extras installed; FAIL here is not a project failure)"
(cd ../backend && python -m services.llm_check) 2>&1 | tee -a "$R"
(cd ../backend && python -m services.embed --check) 2>&1 | tee -a "$R"
cleanup
say "=== $PASS passed, $FAIL failed. Send verify_report.txt (and $TMPD/e2e.log, $TMPD/train.log) to the next chat."
