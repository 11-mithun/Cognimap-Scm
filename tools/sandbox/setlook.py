import json, re, sys
# usage: setlook.py MANIFEST ID LIGHT ENV   (LIGHT / ENV = number or none): text edit of lightScale / envIntensity for one asset, formatting kept
p, aid, light, env = sys.argv[1:5]
s = open(p).read()
m = re.search(r'"id": "%s",( "lightScale": [0-9.]+,)?( "envIntensity": [0-9.]+,)?' % re.escape(aid), s); assert m, f'asset {aid} not found'
new = f'"id": "{aid}",' + (f' "lightScale": {light},' if light != 'none' else '') + (f' "envIntensity": {env},' if env != 'none' else '')
s = s[:m.start()] + new + s[m.end():]; json.loads(s); open(p, 'w').write(s)
