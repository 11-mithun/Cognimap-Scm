import sys, glob
from PIL import Image, ImageDraw
items = [a.split('=', 1) for a in sys.argv[2:]]
ims = [(l, Image.open(sorted(glob.glob(p))[0]).convert('RGB')) for l, p in items]
w, h = ims[0][1].size; cols = 3; rws = (len(ims) + cols - 1) // cols
sh = Image.new('RGB', (w * cols, h * rws)); d = ImageDraw.Draw(sh)
for i, (l, im) in enumerate(ims):
    x, y = (i % cols) * w, (i // cols) * h; sh.paste(im, (x, y)); d.text((x + 8, y + 6), l, fill=(255, 255, 0))
sh.save(sys.argv[1])
