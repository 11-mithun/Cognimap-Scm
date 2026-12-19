#!/bin/bash
# AB165 prep: scratch copy of the BASELINE frontend (copied before the lightScale edit), three 0.165, built. markers ab_*
W=/home/claude/work; L=$W/logs; AB=$W/ab165
step(){ n=$1; shift; [ -f $L/ab_$n.done ] && return 0; "$@" > $L/ab_$n.log 2>&1; rc=$?; echo "${n^^}_EXIT=$rc" >> $L/ab_$n.log; [ $rc -eq 0 ] && touch $L/ab_$n.done; return $rc; }
[ -f $L/ab_copy.done ] || exit 1
cd $AB
step npm npm ci --no-audit --no-fund || exit 1
step pin npm i --no-save --legacy-peer-deps --no-audit --no-fund three@0.165.0 @types/three@0.165.0 || exit 1
node -p "'AB three='+require('three/package.json').version" > $L/ab_versions.txt
NEXT_PUBLIC_API_URL=http://localhost:8000 step build npx next build || { echo failed > $L/chainAB165.finished; exit 1; }
echo done > $L/chainAB165.finished
