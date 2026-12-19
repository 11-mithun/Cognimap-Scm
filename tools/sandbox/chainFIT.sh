#!/bin/bash
# FIT: viewer framing probe, restartable (one .done marker per viewer, starts its own next server when it is down).
# usage: bash chainFIT.sh NAME PORT SERVERDIR STEPS "INDICES" [PREFIX]   (results: logs/fit_NAME.txt, shots/NAME/PREFIX_*.png)
N=$1; PORT=$2; DIR=$3; STEPS=$4; IDX=${5:-0 1 2 3 4 5 6}; P=${6:-$1}
L=/home/claude/work/logs; S=/home/claude/work/shots/$N; mkdir -p $S $L
ensure_server(){ curl -s -o /dev/null http://localhost:$PORT/ && return 0
  (cd $DIR && NEXT_PUBLIC_API_URL=http://localhost:8000 setsid bash -c "echo \$\$ > $L/next_$PORT.pid; exec node_modules/.bin/next start -p $PORT" >> $L/next_$PORT.log 2>&1 &)
  for k in $(seq 1 40); do sleep 1; curl -s -o /dev/null http://localhost:$PORT/ && return 0; done; return 1; }
for i in $IDX; do
  [ -f $L/fit_${N}_$i.done ] && continue
  ensure_server || { echo "server $PORT down" >> $L/fit_$N.txt; exit 1; }
  out=$(cd /home/claude/work/pw-scratch && CH=/tmp/chromium ONLY=$i STEPS=$STEPS node fit_probe.mjs http://localhost:$PORT $S $P 2>&1 | tail -1)
  echo "$out" >> $L/fit_$N.txt
  case "$out" in *'"error"'*) ;; *'"fillMean"'*) touch $L/fit_${N}_$i.done;; esac
done
echo finished > $L/fit_$N.finished
