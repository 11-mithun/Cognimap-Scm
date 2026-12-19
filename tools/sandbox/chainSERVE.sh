#!/bin/bash
# serve the current tree (:3000, chainA build) and the three 0.165 copy (:3001, chainAB165 build) and render the chip on both: three 0.165 reference, then the current tree against it
# before experimenting: mkdir backup; cp frontend/public/models/chip.glb backup/chip.base.glb; cp frontend/public/models/assets.manifest.json backup/manifest.base.json
W=/home/claude/work; L=$W/logs; P=$W/cognimap-scm/frontend/public/models
up(){ curl -s -o /dev/null -m 5 -w '%{http_code}' http://localhost:$1/ 2>/dev/null; }
for i in $(seq 1 360); do [ -f $L/build.done ] && [ -f $L/ab_build.done ] && break; if [ -f $L/chainA.finished ] && [ ! -f $L/build.done ]; then echo BUILD_FAILED > $L/srv.txt; exit 1; fi; sleep 5; done
[ "$(up 3000)" = "200" ] || ( cd $W/cognimap-scm/frontend && setsid nohup npx next start -p 3000 > $L/next3000.log 2>&1 & )
[ "$(up 3001)" = "200" ] || ( cd $W/ab165 && setsid nohup npx next start -p 3001 > $L/next3001.log 2>&1 & )
for i in $(seq 1 60); do [ "$(up 3000)" = "200" ] && [ "$(up 3001)" = "200" ] && break; sleep 3; done
echo "servers 3000=$(up 3000) 3001=$(up 3001)" > $L/srv.txt
cd $W; export ONLY=${ONLY:-4}
bash chainLOOK.sh ref165 3001 none A182
bash chainLOOK.sh cur182 3000 $W/shots/ref165 C182
echo done > $L/chainSERVE.finished
