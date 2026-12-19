#!/bin/bash
# after e2e + probe: clean daimler large pack in a separate DB -> snapshot + model cards -> vitest -> final backend tests + ruff
L=/home/claude/work/logs; W=/home/claude/work
while [ ! -f $L/chainE.finished ]; do sleep 5; done
step(){ n=$1; shift; [ -f $L/$n.done ] && return 0; "$@" > $L/$n.log 2>&1; rc=$?; echo "${n^^}_EXIT=$rc" >> $L/$n.log; [ $rc -eq 0 ] && touch $L/$n.done; return $rc; }
cd $W/cognimap-scm/backend
export APP_ENV=development DATABASE_URL=sqlite:////home/claude/work/snap.db RATE_ENABLED=false CORS_ORIGINS=http://localhost:3000 ARTIFACTS_DIR=/home/claude/work/artifacts_snap PACKS_DIR=/home/claude/work/packs_snap
[ -f $L/g_gen.done ] || { rm -rf $W/snap.db* $W/packs_snap $W/artifacts_snap; mkdir -p $W/packs_snap $W/artifacts_snap; }
step g_gen python -m simulator.generate --company daimler --seed 42 --size large --load || exit 1
step g_train python -m ml.train --pack daimler || exit 1
step g_score python -c "from ml.scoring import score_pack; print(score_pack(1))" || exit 1
step g_snap python -m export.snapshot || exit 1
cd $W/cognimap-scm; step g_cards python tools/model_cards.py sqlite:////home/claude/work/snap.db || exit 1
cd frontend; step g_vitest npm test || exit 1
rm -f $L/test_*.done $L/ruff.done $L/backend_tests.finished; bash $W/backend_tests.sh
[ -f $L/test_pipeline.done ] && [ -f $L/test_api.done ] && [ -f $L/test_ingest_swap.done ] && [ -f $L/test_copilot_ollama.done ] && [ -f $L/ruff.done ] && touch $L/final_backend.ok
echo done > $L/chainG.finished
