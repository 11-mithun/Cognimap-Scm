# usage: python3 compose2.py OUT.png scale DIR_B PRE_B STEP_B DIR_A PRE_A STEP_A i,j,k   -> one row per viewer: before | after (pngs PRE_<i>_<label>_<step>.png)
import sys, glob
from PIL import Image
out, scale = sys.argv[1], float(sys.argv[2]); (db, pb, sb, da, pa, sa), idx = sys.argv[3:9], [int(x) for x in sys.argv[9].split(",")]
def pick(d, p, i, s):
    f = sorted(glob.glob(f"{d}/{p}_{i}_*_{int(s):02d}.png")); return Image.open(f[0]).convert("RGB") if f else None
rows = []
for i in idx:
    a, b = pick(db, pb, i, sb), pick(da, pa, i, sa)
    if a or b: rows.append((a or b.copy().point(lambda v: 0), b or a.copy().point(lambda v: 0)))
w, h = int(rows[0][0].width * scale), int(rows[0][0].height * scale)
sheet = Image.new("RGB", (2 * w + 6, len(rows) * h + (len(rows) - 1) * 6), (60, 60, 60))
for r, (a, b) in enumerate(rows):
    sheet.paste(a.resize((w, h), Image.LANCZOS), (0, r * (h + 6))); sheet.paste(b.resize((w, h), Image.LANCZOS), (w + 6, r * (h + 6)))
sheet.save(out); print(out, sheet.size)
