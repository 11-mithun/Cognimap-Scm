import json, subprocess, sys, glob, os
W = '/home/claude/work'; ref = f'{W}/shots/ref165/A182_4_3D_chip_model.png'
idx = {}
if os.path.exists(f'{W}/logs/sweep_index.txt'):
    for l in open(f'{W}/logs/sweep_index.txt'): n, *p = l.split(); idx[n] = ' '.join(p)
rows = [('cur182', 'baseline M=1 R=0.7 L=0.7', f'{W}/shots/cur182/C182_4_3D_chip_model.png')]
for f in sorted(glob.glob(f'{W}/shots/*/')):
    n = os.path.basename(f.rstrip('/'))
    if n not in ('ref165', 'cur182'): rows.append((n, idx.get(n, '?'), f'{f}{n}_4_3D_chip_model.png'))
pat = sys.argv[1] if len(sys.argv) > 1 else '.'
import re
print(f"{'name':8} {'params':34} {'mean':>5} {'p95':>5} {'madF':>5} {'madC':>5} {'madP':>5} {'hpRatP':>6} {'hpCorP':>6}")
for n, p, img in rows:
    if not re.search(pat, n): continue
    lf = f'{W}/logs/look_{n}.txt'
    if not (os.path.exists(lf) and os.path.exists(img)): print(n, p, 'pending'); continue
    j = json.loads([l for l in open(lf) if l.startswith('{')][0])
    c = json.loads(subprocess.check_output(['node', 'cmp.mjs', ref, img], cwd=f'{W}/pw-scratch'))
    print(f"{n:8} {p:34} {j['meanLum']:5} {j['p95Lum']:5} {c['full']['mad']:5} {c['centre']['mad']:5} {c['plaque']['mad']:5} {c['plaque']['hpRatio']:6} {c['plaque']['hpCorr']:6}  console={j['console']}")
print('reference: mean 86.3 p95 112; plaque hpRatP 1.0 / hpCorP 1.0 = same marking visibility as three 0.165')
