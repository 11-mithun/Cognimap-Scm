#!/bin/bash
# I: python deps (pip, foreground-style with timeout 290, retried until it succeeds) -> marker
L=/home/claude/work/logs; cd /home/claude/work/cognimap-scm/backend
if [ ! -f $L/pip.done ]; then
  for i in 1 2 3 4 5 6 7 8; do
    timeout 290 pip install -r requirements.txt --break-system-packages --ignore-installed PyJWT > $L/pip_$i.log 2>&1 && { touch $L/pip.done; break; }
  done
fi
[ -f $L/pip.done ] || exit 1
echo done > $L/chainI.finished
