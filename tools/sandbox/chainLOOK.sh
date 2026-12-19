#!/bin/bash
# LOOK: viewer look probe on a running server (all viewers, or ONLY=i,j), restartable via logs/look_NAME.done
# usage: bash chainLOOK.sh NAME PORT [REFDIR] [PREFIX]   (pictures: shots/NAME/PREFIX_i_label.png, stats: logs/look_NAME.txt)
N=$1; PORT=${2:-3000}; REF=${3:-none}; P=${4:-A182}; L=/home/claude/work/logs; S=/home/claude/work/shots/$N; mkdir -p $S
[ -f $L/look_$N.done ] && exit 0
cd /home/claude/work/pw-scratch && CH=/tmp/chromium node look_probe.mjs http://localhost:$PORT $S $REF $P > $L/look_$N.txt 2>&1 && touch $L/look_$N.done
echo "LOOK_${N}_EXIT=$?" >> $L/look_$N.txt
