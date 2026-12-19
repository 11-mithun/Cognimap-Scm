import json, struct, sys, io
from PIL import Image
# glbimg.py SRC.glb OUTDIR -> extracts embedded images, prints size/mode/alpha stats and which material slot uses each image
src, out = sys.argv[1], sys.argv[2]
import os; os.makedirs(out, exist_ok=True)
b = open(src, 'rb').read(); off = 12; chunks = []
while off < len(b):
    ln, ty = struct.unpack('<I4s', b[off:off + 8]); chunks.append(b[off + 8:off + 8 + ln]); off += 8 + ln
j = json.loads(chunks[0].decode().rstrip(' \x00')); binc = chunks[1]
def srcidx(t):
    tx = j['textures'][t]; return tx.get('source', tx.get('extensions', {}).get('EXT_texture_webp', {}).get('source'))
use = {}
for m in j['materials']:
    p = m.get('pbrMetallicRoughness', {})
    for slot, d in (('base', p.get('baseColorTexture')), ('metalRough', p.get('metallicRoughnessTexture')), ('normal', m.get('normalTexture')), ('emissive', m.get('emissiveTexture')), ('occlusion', m.get('occlusionTexture'))):
        if d: use.setdefault(srcidx(d['index']), []).append(f"{m['name']}.{slot}")
for i, im in enumerate(j['images']):
    bv = j['bufferViews'][im['bufferView']]; data = binc[bv.get('byteOffset', 0):bv.get('byteOffset', 0) + bv['byteLength']]
    ext = im.get('mimeType', 'image/webp').split('/')[-1]; open(f'{out}/img{i}.{ext}', 'wb').write(data)
    pi = Image.open(io.BytesIO(data)); info = {'img': i, 'mime': im.get('mimeType'), 'bytes': len(data), 'size': pi.size, 'mode': pi.mode, 'used': use.get(i)}
    if 'A' in pi.getbands():
        a = pi.getchannel('A'); lo, hi = a.getextrema(); h = a.histogram(); info['alpha'] = {'min': lo, 'max': hi, 'pctBelow255': round(100 * (sum(h[:255])) / (pi.size[0] * pi.size[1]), 2)}
    print(json.dumps(info))
    rgb = pi.convert('RGB'); print('   RGB mean', [round(x, 1) for x in __import__('PIL.ImageStat', fromlist=['x']).Stat(rgb).mean], ' G(rough) extrema', rgb.getchannel('G').getextrema(), ' B(metal) extrema', rgb.getchannel('B').getextrema())
    rgb.save(f'{out}/img{i}.png')
