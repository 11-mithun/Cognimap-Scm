#!/bin/bash
# AB: warehouse/viewer look, three 0.182 (main tree, already built) vs three 0.165 (scratch copy). Restartable via .done markers.
W=/home/claude/work; L=$W/logs; AB=$W/ab165
step(){ n=$1; shift; [ -f $L/ab_$n.done ] && return 0; "$@" > $L/ab_$n.log 2>&1; rc=$?; echo "${n^^}_EXIT=$rc" >> $L/ab_$n.log; [ $rc -eq 0 ] && touch $L/ab_$n.done; return $rc; }
stopgrp(){ [ -f $L/$1.pid ] && kill -- -$(cat $L/$1.pid) 2>/dev/null; rm -f $L/$1.pid; }
if [ ! -f $L/ab_copy.done ]; then rm -rf $AB; mkdir -p $AB; (cd $W/cognimap-scm/frontend && tar cf - --exclude=node_modules --exclude=.next --exclude=tsconfig.tsbuildinfo .) | (cd $AB && tar xf -) && touch $L/ab_copy.done; fi
[ -f $L/ab_copy.done ] || exit 1
cd $AB
step npm npm ci --no-audit --no-fund || exit 1
step pin npm i --no-save --legacy-peer-deps --no-audit --no-fund three@0.165.0 @types/three@0.165.0 || exit 1
node -p "'AB three='+require('three/package.json').version" > $L/ab_versions.txt
(cd $W/cognimap-scm/frontend && node -p "'MAIN three='+require('three/package.json').version") >> $L/ab_versions.txt
NEXT_PUBLIC_API_URL=http://localhost:8000 step build npx next build || exit 1
CH=$(grep -o 'CHROMIUM_PATH=.*' $L/pw_setup.log | tail -1 | cut -d= -f2)
stopgrp next; stopgrp nextab; sleep 1
cd $W/cognimap-scm/frontend; NEXT_PUBLIC_API_URL=http://localhost:8000 setsid node_modules/.bin/next start -p 3000 > $L/ab_next_main.log 2>&1 & echo $! > $L/next.pid
cd $AB; NEXT_PUBLIC_API_URL=http://localhost:8000 setsid node_modules/.bin/next start -p 3001 > $L/ab_next_copy.log 2>&1 & echo $! > $L/nextab.pid
for i in $(seq 1 60); do a=$(curl -s -o /dev/null -w '%{http_code}' http://localhost:3000/credits); b=$(curl -s -o /dev/null -w '%{http_code}' http://localhost:3001/credits); [ "$a" = 200 ] && [ "$b" = 200 ] && break; sleep 2; done
cd $W/pw-scratch; cp $W/ab_probe.mjs . 
CH=$CH timeout 600 node ab_probe.mjs http://localhost:3000 http://localhost:3001 $L/ab_shots > $L/ab_probe.txt 2>&1; echo "PROBE_EXIT=$?" >> $L/ab_probe.txt
stopgrp next; stopgrp nextab
touch $L/ab_probe.done; echo done > $L/chainAB.finished
