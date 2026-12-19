# usage: python3 compose.py OUT.png scale STEP DIR1 PREFIX1 [DIR2 PREFIX2]  -> contact sheet: one row per set, one column per viewer (step STEP of each)
import sys, glob, os
from PIL import Image, ImageDraw
out, scale, step = sys.argv[1], float(sys.argv[2]), int(sys.argv[3]); sets = list(zip(sys.argv[4::2], sys.argv[5::2]))
rows = []
for d, pre in sets:
    files = sorted(glob.glob(f"{d}/{pre}_*_{step:02d}.png"), key=lambda f: int(os.path.basename(f).split("_")[1]))
    rows.append([Image.open(f).convert("RGB") for f in files])
n = max(len(r) for r in rows); w, h = rows[0][0].size; w, h = int(w * scale), int(h * scale)
sheet = Image.new("RGB", (n * w, len(rows) * h), (20, 20, 20))
for ri, r in enumerate(rows):
    for ci, im in enumerate(r): sheet.paste(im.resize((w, h), Image.LANCZOS), (ci * w, ri * h))
sheet.save(out); print(out, sheet.size)
