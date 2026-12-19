#!/bin/bash
# usage: e2e_run.sh LABEL [playwright args]   (needs a finished `next build` and verify.db from e2e_data.sh)
L=/home/claude/work/logs; LABEL=${1:-run}; shift
CH=$(grep -o 'CHROMIUM_PATH=.*' $L/pw_setup.log | tail -1 | cut -d= -f2)
stopgrp(){ [ -f $L/$1.pid ] && kill -- -$(cat $L/$1.pid) 2>/dev/null; rm -f $L/$1.pid; }
stopgrp next; stopgrp uvicorn; sleep 1
cd /home/claude/work/cognimap-scm/backend
export APP_ENV=development DATABASE_URL=sqlite:////home/claude/work/verify.db RATE_ENABLED=false CORS_ORIGINS=http://localhost:3000 ARTIFACTS_DIR=/home/claude/work/artifacts PACKS_DIR=/home/claude/work/packs
setsid python -m uvicorn asgi:app --port 8000 > $L/uvicorn_$LABEL.log 2>&1 & echo $! > $L/uvicorn.pid
cd ../frontend
NEXT_PUBLIC_API_URL=http://localhost:8000 setsid node_modules/.bin/next start -p 3000 > $L/next_$LABEL.log 2>&1 & echo $! > $L/next.pid
for i in $(seq 1 60); do
  a=$(curl -s -o /dev/null -w "%{http_code}" http://localhost:8000/api/carbon/summary); b=$(curl -s -o /dev/null -w "%{http_code}" http://localhost:3000/login)
  [ "$a" = "401" ] && [ "$b" = "200" ] && break; sleep 2
done
echo "READY api=$a web=$b" > $L/e2e_$LABEL.log
export PW_CHROMIUM_PATH=$CH PW_CHROMIUM_ARGS="--no-sandbox --disable-dev-shm-usage --use-gl=angle --use-angle=swiftshader --enable-unsafe-swiftshader --ignore-gpu-blocklist" E2E_EMAIL=e2e@local.test E2E_PASSWORD=e2e-long-password-1
npx playwright test --reporter=line "$@" >> $L/e2e_$LABEL.log 2>&1; echo "E2E_EXIT=$?" >> $L/e2e_$LABEL.log
stopgrp next; stopgrp uvicorn
echo finished > $L/e2e_$LABEL.finished
