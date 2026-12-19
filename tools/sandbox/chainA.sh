#!/bin/bash
# frontend baseline: npm ci -> tsc -> lint -> vitest -> build (idempotent via .done markers)
L=/home/claude/work/logs; cd /home/claude/work/cognimap-scm/frontend
step(){ n=$1; shift; [ -f $L/$n.done ] && return 0; "$@" > $L/$n.log 2>&1; rc=$?; echo "${n^^}_EXIT=$rc" >> $L/$n.log; [ $rc -eq 0 ] && touch $L/$n.done; return $rc; }
if [ ! -f $L/npm.done ]; then rm -rf node_modules; npm ci > $L/npm_ci.log 2>&1 && touch $L/npm.done; fi
[ -f $L/npm.done ] || exit 1
step tsc npx tsc --noEmit
step lint npm run lint
step vitest npm test
NEXT_PUBLIC_API_URL=http://localhost:8000 step build npx next build
echo done > $L/chainA.finished
