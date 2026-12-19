#!/bin/bash
# M: stop the main server, rebuild the main frontend, then run the 'after' framing probe (restartable via chainFIT markers)
L=/home/claude/work/logs; F=/home/claude/work/cognimap-scm/frontend
python3 /home/claude/work/stopsrv.py next-server
sleep 1; cd $F && NEXT_PUBLIC_API_URL=http://localhost:8000 npx next build > $L/m_build.log 2>&1; echo "M_BUILD_EXIT=$?" >> $L/m_build.log
rm -f $L/fit_after_*.done $L/fit_after.finished $L/fit_after.txt; rm -rf /home/claude/work/shots/after
bash /home/claude/work/chainFIT.sh after 3000 $F 12 "0 1 2 3 4 5 6" A
