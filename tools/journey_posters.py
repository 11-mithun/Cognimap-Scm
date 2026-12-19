"""Create lightweight schematic WebP fallback posters (original drawings, not GLB renders)."""
from pathlib import Path
from PIL import Image, ImageDraw
ROOT=Path(__file__).resolve().parents[1]/'frontend/public/img/posters'
PALETTE={'container':'#7f9db9','truck':'#f5a45f','ship':'#42c8bf','warehouse':'#e6c79d','chip':'#95a6ff','transformer':'#efd75f','engine':'#e2795b'}

def make(name,c):
    im=Image.new('RGB',(640,400),'#09131e');d=ImageDraw.Draw(im)
    for y in range(0,400,32):d.line((0,y,640,y),fill='#122435')
    for x in range(0,640,32):d.line((x,0,x,400),fill='#122435')
    def poly(points):d.polygon(points,fill=c,outline='#ecf7ff',width=2)
    def rect(b):d.rectangle(b,outline=c,width=5)
    def circle(x,y,r):d.ellipse((x-r,y-r,x+r,y+r),fill='#142435',outline=c,width=5)
    if name=='container':
        poly([(130,140),(400,100),(510,160),(240,210)]);poly([(130,140),(240,210),(240,310),(130,240)]);rect((240,210,510,310));
        for x in range(260,510,24):d.line((x,216,x,304),fill=c,width=3)
    elif name=='truck':
        rect((80,130,380,270));poly([(380,180),(480,180),(540,235),(540,270),(380,270)]);rect((425,190,477,230));circle(170,275,35);circle(465,275,35)
    elif name=='ship':
        poly([(80,230),(560,230),(500,300),(170,300)]);rect((130,160,350,230));rect((380,125,470,230));d.line((425,125,425,85),fill=c,width=5)
    elif name=='warehouse':
        poly([(100,180),(320,80),(540,180)]);rect((120,180,520,320));
        for x in [165,280,395]:rect((x,230,x+80,320))
    elif name=='chip':
        rect((220,100,420,300));rect((260,140,380,260));
        for x in range(230,420,22):d.line((x,65,x,100),fill=c,width=5);d.line((x,300,x,335),fill=c,width=5)
        for y in range(110,300,22):d.line((185,y,220,y),fill=c,width=5);d.line((420,y,455,y),fill=c,width=5)
    elif name=='transformer':
        rect((175,150,465,310));
        for x in range(195,455,24):d.line((x,160,x,300),fill=c,width=5)
        for x in (230,320,410):d.line((x,150,x,80),fill=c,width=6);circle(x,80,12)
    else:
        rect((140,150,445,270));rect((190,95,400,150));rect((190,270,400,315));circle(445,210,75);circle(445,210,35);circle(140,210,45)
    d.text((25,24),'COGNIMAP / SCHEMATIC',fill='#b7c7da');d.text((25,355),name.upper(),fill=c)
    im.save(ROOT/(name+'.webp'),quality=82)
if __name__=='__main__':
    ROOT.mkdir(parents=True,exist_ok=True)
    for name,c in PALETTE.items():make(name,c)
