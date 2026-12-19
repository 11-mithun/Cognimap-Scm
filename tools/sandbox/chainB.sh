#!/bin/bash
# e2e data: daimler large seed 42 -> load -> train -> score (idempotent via .done markers)
L=/home/claude/work/logs; while [ ! -f $L/chainI.finished ]; do sleep 5; done; cd /home/claude/work/cognimap-scm/backend
export APP_ENV=development DATABASE_URL=sqlite:////home/claude/work/verify.db RATE_ENABLED=false CORS_ORIGINS=http://localhost:3000 ARTIFACTS_DIR=/home/claude/work/artifacts PACKS_DIR=/home/claude/work/packs
step(){ n=$1; shift; [ -f $L/$n.done ] && return 0; "$@" > $L/$n.log 2>&1; rc=$?; echo "${n^^}_EXIT=$rc" >> $L/$n.log; [ $rc -eq 0 ] && touch $L/$n.done; return $rc; }
if [ ! -f $L/gen.done ]; then mkdir -p /home/claude/work/packs /home/claude/work/artifacts; rm -rf /home/claude/work/verify.db* /home/claude/work/packs/* /home/claude/work/artifacts/*; python cli.py create-user --email e2e@local.test --role planner --password e2e-long-password-1 > $L/user.log 2>&1; fi
step gen python -m simulator.generate --company daimler --seed 42 --size large --load || exit 1
step train python -m ml.train --pack daimler || exit 1
step score python -c "from ml.scoring import score_pack; print(score_pack(1))" || exit 1
echo done > $L/chainB.finished
