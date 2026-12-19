import io, json, struct, sys
from PIL import Image
# glbtex.py SRC.glb DST.glb MATERIAL base=K metal=K
#   re-grades the embedded plaque textures of MATERIAL (contrast gain around white): v' = 255 - K*(255 - v)
#   base=K on the baseColor texture (K<1 lighter marks, K>1 darker), metal=K on the B (metalness) channel of the metallicRoughness texture (K>1 = marks less metallic)
src, dst, mat, *kv = sys.argv[1:]; k = dict(a.split('=') for a in kv)
b = open(src, 'rb').read(); off = 12; chunks = []
while off < len(b):
    ln, ty = struct.unpack('<I4s', b[off:off + 8]); chunks.append([ty, bytearray(b[off + 8:off + 8 + ln])]); off += 8 + ln
j = json.loads(chunks[0][1].decode().rstrip(' \x00')); binc = chunks[1][1]
m = [x for x in j['materials'] if x['name'] == mat]; assert len(m) == 1; p = m[0]['pbrMetallicRoughness']
def img_of(tex): t = j['textures'][tex['index']]; return t.get('source', t.get('extensions', {}).get('EXT_texture_webp', {}).get('source'))
def lut(g): return [max(0, min(255, round(255 - g * (255 - i)))) for i in range(256)]
def replace(imgidx, data):
    global binc
    while len(binc) % 4: binc.append(0)
    bv = j['bufferViews'][j['images'][imgidx]['bufferView']]; bv['byteOffset'] = len(binc); bv['byteLength'] = len(data); binc += data
    while len(binc) % 4: binc.append(0)
def reencode(imgidx, fn):
    bv = j['bufferViews'][j['images'][imgidx]['bufferView']]; im = Image.open(io.BytesIO(bytes(binc[bv.get('byteOffset', 0):bv.get('byteOffset', 0) + bv['byteLength']]))).convert('RGB')
    out = io.BytesIO(); fn(im).save(out, 'WEBP', quality=92, method=4); replace(imgidx, out.getvalue())
if 'base' in k and float(k['base']) != 1.0: reencode(img_of(p['baseColorTexture']), lambda im: im.point(lut(float(k['base'])) * 3))
if 'metal' in k and float(k['metal']) != 1.0:
    def f(im): r, g, bl = im.split(); return Image.merge('RGB', (r, g, bl.point(lut(float(k['metal'])))))
    reencode(img_of(p['metallicRoughnessTexture']), f)
j['buffers'][0]['byteLength'] = len(binc); chunks[1][1] = binc
js = json.dumps(j, separators=(',', ':')).encode(); js += b' ' * (-len(js) % 4); chunks[0][1] = bytearray(js)
body = b''.join(struct.pack('<I4s', len(c), t) + bytes(c) for t, c in chunks); open(dst, 'wb').write(struct.pack('<4sII', b'glTF', 2, 12 + len(body)) + body); print('wrote', dst, len(body) + 12, 'bytes', kv)
