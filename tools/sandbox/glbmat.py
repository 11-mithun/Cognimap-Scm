import json, struct, sys
# usage: glbmat.py SRC.glb                       -> list materials
#        glbmat.py SRC.glb DST.glb MAT:k=v,k=v [MAT2:k=v ...] -> write DST with pbrMetallicRoughness edits (keys: base, metallic, roughness)
def load(path):
    b = open(path, 'rb').read(); magic, ver, _ = struct.unpack('<4sII', b[:12]); assert magic == b'glTF' and ver == 2
    off, chunks = 12, []
    while off < len(b):
        ln, ty = struct.unpack('<I4s', b[off:off + 8]); chunks.append([ty, b[off + 8:off + 8 + ln]]); off += 8 + ln
    return chunks, json.loads(chunks[0][1].decode('utf-8').rstrip(' \x00'))
def summ(m):
    p = m.get('pbrMetallicRoughness', {})
    d = {'name': m.get('name'), 'base': p.get('baseColorFactor'), 'baseTex': 'baseColorTexture' in p, 'metal': p.get('metallicFactor', 'default1'),
         'rough': p.get('roughnessFactor', 'default1'), 'mrTex': 'metallicRoughnessTexture' in p, 'normalTex': 'normalTexture' in m,
         'emissive': m.get('emissiveFactor'), 'alpha': m.get('alphaMode'), 'ext': list(m.get('extensions', {}).keys()) or None}
    return {k: v for k, v in d.items() if v not in (None, False)}
src = sys.argv[1]; chunks, j = load(src)
if len(sys.argv) == 2:
    print('extensionsUsed:', j.get('extensionsUsed'), '| meshes:', len(j.get('meshes', [])), '| images:', len(j.get('images', [])))
    for m in j.get('materials', []): print(json.dumps(summ(m)))
else:
    dst, *groups = sys.argv[2:]
    for g in groups:
        name, _, kvs = g.partition(':')
        ms = [m for m in j['materials'] if m.get('name') == name]; assert len(ms) == 1, [m.get('name') for m in j['materials']]
        p = ms[0].setdefault('pbrMetallicRoughness', {})
        for a in kvs.split(','):
            k, v = a.split('=')
            if k == 'base': p['baseColorFactor'] = [float(v)] * 3 + [1.0]
            else: p[{'metallic': 'metallicFactor', 'roughness': 'roughnessFactor'}[k]] = float(v)
    js = json.dumps(j, separators=(',', ':')).encode('utf-8'); js += b' ' * (-len(js) % 4); chunks[0][1] = js
    body = b''.join(struct.pack('<I4s', len(c), t) + c for t, c in chunks)
    open(dst, 'wb').write(struct.pack('<4sII', b'glTF', 2, 12 + len(body)) + body); print('wrote', dst, groups)
