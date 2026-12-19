# usage: python3 stopsrv.py SUBSTRING [SUBSTRING ...]  -> SIGKILL every process whose command line contains one of the substrings.
# Skips itself and all its ancestors (a shell whose own command line holds the pattern, e.g. `bash -c "python3 stopsrv.py next-server"`, must survive).
# Why: `setsid cmd & echo $!` records a PID that is often not the server (setsid forks) and never a process-group id, so os.killpg(pidfile) fails silently.
import os, signal, sys
pats = sys.argv[1:]; skip = set(); p = os.getpid()
while p > 1:
    skip.add(p)
    try: s = open(f"/proc/{p}/stat").read(); p = int(s[s.rindex(")") + 2:].split()[1])
    except Exception: break
killed = []
for d in filter(str.isdigit, os.listdir("/proc")):
    pid = int(d)
    if pid in skip: continue
    try: cmd = open(f"/proc/{pid}/cmdline", "rb").read().replace(b"\0", b" ").decode(errors="ignore")
    except Exception: continue
    if any(x in cmd for x in pats):
        try: os.kill(pid, signal.SIGKILL); killed.append(pid)
        except Exception: pass
print("stopsrv killed:", killed)
