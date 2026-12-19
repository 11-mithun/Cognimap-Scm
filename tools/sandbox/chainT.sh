#!/bin/bash
# T: Tailwind 4 gate in the isolated copy: tsc -> lint -> vitest -> build -> screenshots -> diffs (waits for chain P1)
W=/home/claude/work; L=$W/logs; FE=$W/tw4/frontend
step(){ n=$1; shift; [ -f $L/t_$n.done ] && return 0; "$@" > $L/t_$n.log 2>&1; rc=$?; echo "${n^^}_EXIT=$rc" >> $L/t_$n.log; [ $rc -eq 0 ] && touch $L/t_$n.done; return $rc; }
while [ ! -f $L/chainP1.finished ]; do sleep 5; done
cd $FE
step tsc npx tsc --noEmit || exit 1
step lint npm run lint || exit 1
step vitest npm test || exit 1
NEXT_PUBLIC_API_URL=http://localhost:8000 step build npx next build || exit 1
step shots_after bash $W/shots_run.sh after $FE || exit 1
cd $W/shots
node diff.mjs $W/shots_out/before $W/shots_out/before2 $W/shots_out/diff_AA > $L/diff_AA.txt 2>&1
node diff.mjs $W/shots_out/before $W/shots_out/after $W/shots_out/diff_AB > $L/diff_AB.txt 2>&1
echo done > $L/chainT.finished
