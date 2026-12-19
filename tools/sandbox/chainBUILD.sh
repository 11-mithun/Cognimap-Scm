#!/bin/bash
# sequential builds (two parallel Next builds risk OOM on 4 GB): current tree, then the three 0.165 copy; all steps idempotent via markers
W=/home/claude/work
bash $W/chainA.sh; bash $W/chainAB165.sh
echo done > $W/logs/chainBUILD.finished
