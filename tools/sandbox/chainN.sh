#!/bin/bash
# N: frontend gates after a source change: tsc -> lint -> vitest -> build (markers n_*, all steps run so every failure shows at once)
L=/home/claude/work/logs; cd /home/claude/work/cognimap-scm/frontend
rm -f $L/n_*.done $L/chainN.finished
step(){ n=$1; shift; "$@" > $L/$n.log 2>&1; rc=$?; echo "${n^^}_EXIT=$rc" >> $L/$n.log; [ $rc -eq 0 ] && touch $L/$n.done; return $rc; }
step n_tsc npx tsc --noEmit
step n_lint npm run lint
step n_vitest npm test
NEXT_PUBLIC_API_URL=http://localhost:8000 step n_build npx next build
echo done > $L/chainN.finished
