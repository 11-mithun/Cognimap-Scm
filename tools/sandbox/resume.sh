#!/bin/bash
# idempotent launcher: after a reboot (boot_id changed) clear stale server PIDs; start every chain that is neither alive nor finished
W=/home/claude/work; L=$W/logs
B=$(cat /proc/sys/kernel/random/boot_id); if [ "$(cat $L/boot_id 2>/dev/null)" != "$B" ]; then rm -f $L/uvicorn.pid $L/next.pid $L/chain*.pid; echo $B > $L/boot_id; echo "REBOOT_DETECTED $(date -u +%H:%M)" >> $L/reboots.log; fi
for c in "$@"; do
  [ -f $L/$c.finished ] && continue
  if [ -f $L/$c.pid ] && ps -p $(cat $L/$c.pid) -o args= 2>/dev/null | grep -q "$c.sh"; then continue; fi
  setsid nohup bash $W/$c.sh > /dev/null 2>&1 & echo $! > $L/$c.pid
done
