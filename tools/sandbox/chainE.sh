#!/bin/bash
# 3D probe after Lighthouse: servers up, run probe3d.mjs, servers down
L=/home/claude/work/logs; W=/home/claude/work
while [ ! -f $L/chainD.finished ] || [ ! -f $L/chainF.finished ]; do sleep 5; done
[ -f $L/probe.done ] && { echo done > $L/chainE.finished; exit 0; }
CH=$(grep -o 'CHROMIUM_PATH=.*' $L/pw_setup.log | tail -1 | cut -d= -f2)
stopgrp(){ [ -f $L/$1.pid ] && kill -- -$(cat $L/$1.pid) 2>/dev/null; rm -f $L/$1.pid; }
stopgrp next; stopgrp uvicorn; sleep 1
cd $W/cognimap-scm/backend
export APP_ENV=development DATABASE_URL=sqlite:////home/claude/work/verify.db RATE_ENABLED=false CORS_ORIGINS=http://localhost:3000 ARTIFACTS_DIR=/home/claude/work/artifacts PACKS_DIR=/home/claude/work/packs
setsid python -m uvicorn asgi:app --port 8000 > $L/uvicorn_probe.log 2>&1 & echo $! > $L/uvicorn.pid
cd ../frontend; NEXT_PUBLIC_API_URL=http://localhost:8000 setsid node_modules/.bin/next start -p 3000 > $L/next_probe.log 2>&1 & echo $! > $L/next.pid
for i in $(seq 1 60); do [ "$(curl -s -o /dev/null -w '%{http_code}' http://localhost:3000/login)" = "200" ] && break; sleep 2; done
cd $W/pw-scratch; (npm ls pngjs >/dev/null 2>&1 || npm i pngjs >> $L/pw_setup.log 2>&1)
CH=$CH timeout 420 node probe3d.mjs > $L/probe3d.txt 2>&1; echo "PROBE_EXIT=$?" >> $L/probe3d.txt
stopgrp next; stopgrp uvicorn; touch $L/probe.done; echo done > $L/chainE.finished
