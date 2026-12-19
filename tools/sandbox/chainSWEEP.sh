#!/bin/bash
# generic chip sweep: candidates in sweep_list.txt, one per line "NAME texBase texMetal lidBase plateBase lightScale"; restores the base files at the end
W=/home/claude/work; L=$W/logs; P=$W/cognimap-scm/frontend/public/models
up(){ curl -s -o /dev/null -m 5 -w '%{http_code}' http://localhost:$1/ 2>/dev/null; }
[ "$(up 3000)" = "200" ] || ( cd $W/cognimap-scm/frontend && setsid nohup npx next start -p 3000 > $L/next3000.log 2>&1 & )
for i in $(seq 1 40); do [ "$(up 3000)" = "200" ] && break; sleep 3; done
cd $W; export ONLY=4
while read n kb km lid plate l; do [ -z "$n" ] && continue; [ -f $L/look_$n.done ] && continue
  python3 $W/glbtex.py $W/backup/chip.base.glb /tmp/chipT.glb CPUText base=$kb metal=$km > /dev/null && python3 $W/glbmat.py /tmp/chipT.glb $P/chip.glb CPUCase:base=$lid CPUText:base=$plate > /dev/null || continue
  cp $W/backup/manifest.base.json $P/assets.manifest.json; python3 $W/setlook.py $P/assets.manifest.json chip $l none || continue
  bash chainLOOK.sh $n 3000 $W/shots/ref165 $n; echo "$n texBase=$kb texMetal=$km lid=$lid plate=$plate L=$l" >> $L/sweep_index.txt
done < $W/sweep_list.txt
cp $W/backup/manifest.base.json $P/assets.manifest.json; cp $W/backup/chip.base.glb $P/chip.glb
echo done > $L/chainSWEEP.finished
