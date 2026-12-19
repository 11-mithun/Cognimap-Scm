#!/bin/bash
# post-bump gate: lint -> vitest -> build -> all Playwright specs (markers prefixed c_)
L=/home/claude/work/logs; cd /home/claude/work/cognimap-scm/frontend
step(){ n=$1; shift; [ -f $L/c_$n.done ] && return 0; "$@" > $L/c_$n.log 2>&1; rc=$?; echo "${n^^}_EXIT=$rc" >> $L/c_$n.log; [ $rc -eq 0 ] && touch $L/c_$n.done; return $rc; }
step lint npm run lint || exit 1
step vitest npm test || exit 1
NEXT_PUBLIC_API_URL=http://localhost:8000 step build npx next build || exit 1
[ -f $L/c_e2e.done ] || { bash /home/claude/work/e2e_run.sh deps1; grep -q "E2E_EXIT=0" $L/e2e_deps1.log && touch $L/c_e2e.done; }
echo done > $L/chainC.finished
