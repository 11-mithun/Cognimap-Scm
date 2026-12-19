#!/bin/bash
# Lighthouse (sandbox, desktop preset): landing x3, login/credits/track x1; waits for chain C (e2e) to finish first
L=/home/claude/work/logs; W=/home/claude/work
while [ ! -f $L/chainF.finished ]; do sleep 5; done
[ -f $L/lh.done ] && { echo done > $L/chainD.finished; exit 0; }
CH=$(grep -o 'CHROMIUM_PATH=.*' $L/pw_setup.log | tail -1 | cut -d= -f2)
stopgrp(){ [ -f $L/$1.pid ] && kill -- -$(cat $L/$1.pid) 2>/dev/null; rm -f $L/$1.pid; }
stopgrp next; stopgrp uvicorn; sleep 1
cd $W/cognimap-scm/backend
export APP_ENV=development DATABASE_URL=sqlite:////home/claude/work/verify.db RATE_ENABLED=false CORS_ORIGINS=http://localhost:3000 ARTIFACTS_DIR=/home/claude/work/artifacts PACKS_DIR=/home/claude/work/packs
setsid python -m uvicorn asgi:app --port 8000 > $L/uvicorn_lh.log 2>&1 & echo $! > $L/uvicorn.pid
cd ../frontend; NEXT_PUBLIC_API_URL=http://localhost:8000 setsid node_modules/.bin/next start -p 3000 > $L/next_lh.log 2>&1 & echo $! > $L/next.pid
for i in $(seq 1 60); do [ "$(curl -s -o /dev/null -w '%{http_code}' http://localhost:3000/login)" = "200" ] && break; sleep 2; done
mkdir -p $W/lh; cd $W/pw-scratch
FLAGS="--no-sandbox --disable-dev-shm-usage --use-gl=angle --use-angle=swiftshader --enable-unsafe-swiftshader --ignore-gpu-blocklist --headless=new"
run(){ CHROME_PATH=$CH timeout 170 npx lighthouse "http://localhost:3000$1" --preset=desktop --only-categories=performance,accessibility,best-practices,seo --chrome-flags="$FLAGS" --output=json --output-path=$W/lh/$2.json --quiet > $L/lh_$2.log 2>&1; }
run / land1; run / land2; run / land3
python3 - <<'PY' > $L/lh_summary.txt
import json,glob,os
for f in sorted(glob.glob('/home/claude/work/lh/*.json')):
    d=json.load(open(f)); c=d['categories']; a=d['audits']
    errs=[k for k,v in a.items() if v.get('scoreDisplayMode')=='error']
    tr=a.get('total-byte-weight',{}).get('numericValue',0)/1024
    print(os.path.basename(f), {k:round((v['score'] or 0)*100) for k,v in c.items()}, 'LCP',a['largest-contentful-paint'].get('displayValue'), 'CLS',a['cumulative-layout-shift'].get('displayValue'), 'transferKiB',round(tr), 'runtimeError',d.get('runtimeError',{}).get('code'), 'errorAudits',errs)
PY
stopgrp next; stopgrp uvicorn; touch $L/lh.done; echo done > $L/chainD.finished
