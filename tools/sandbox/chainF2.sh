#!/bin/bash
# F2 = chainF that waits for chainB (pack ready) before the e2e step, so the frontend part can overlap with pip + pack generation
W=/home/claude/work; L=$W/logs; FE=$W/cognimap-scm/frontend
step(){ n=$1; shift; [ -f $L/f_$n.done ] && return 0; "$@" > $L/f_$n.log 2>&1; rc=$?; echo "${n^^}_EXIT=$rc" >> $L/f_$n.log; [ $rc -eq 0 ] && touch $L/f_$n.done; return $rc; }
cd $FE
[ -f $L/f_npm.done ] || rm -rf node_modules .next
step npm npm ci || exit 1
step tsc npx tsc --noEmit || exit 1
step lint npm run lint || exit 1
step vitest npm test || exit 1
NEXT_PUBLIC_API_URL=http://localhost:8000 step build npx next build || exit 1
while [ ! -f $L/chainB.finished ]; do sleep 5; done
[ -f $L/f_e2e.done ] || { bash $W/e2e_run.sh final; grep -q "E2E_EXIT=0" $L/e2e_final.log && touch $L/f_e2e.done; }
[ -f $L/f_e2e.done ] || exit 1
echo done > $L/chainF.finished; echo done > $L/chainF2.finished
