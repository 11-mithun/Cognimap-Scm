#!/bin/bash
# P1: wait for backend tests -> data pack (chainB) -> baseline (Tailwind 3.4) screenshots twice (A/A noise floor)
W=/home/claude/work; L=$W/logs
step(){ n=$1; shift; [ -f $L/$n.done ] && return 0; "$@" > $L/$n.log 2>&1; rc=$?; echo "${n^^}_EXIT=$rc" >> $L/$n.log; [ $rc -eq 0 ] && touch $L/$n.done; return $rc; }
while [ ! -f $L/backend_tests.finished ]; do sleep 5; done
bash $W/chainB.sh || exit 1
step shots_before bash $W/shots_run.sh before $W/cognimap-scm/frontend || exit 1
step shots_before2 bash $W/shots_run.sh before2 $W/cognimap-scm/frontend || exit 1
echo done > $L/chainP1.finished
