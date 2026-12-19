"""Optional, separately locked local browser libraries. Does not alter core npm lock."""
from pathlib import Path
import shutil
import subprocess
import sys
import json

ROOT = Path(__file__).resolve().parents[1]
base = ROOT / 'frontend' / '.vector-runtime'
base.mkdir(exist_ok=True)
manifest = base / 'package.json'
manifest.write_text(json.dumps({'name':'cognimap-vector-runtime','private':True,'version':'1.0.0','dependencies':{'maplibre-gl':'5.24.2','pmtiles':'4.4.1'}},indent=2))
npm = shutil.which('npm.cmd') or shutil.which('npm')
if not npm:
    sys.exit('Install Node.js and npm first')
cmd = 'ci' if (base / 'package-lock.json').exists() else 'install'
subprocess.run([npm,cmd,'--ignore-scripts','--no-fund'],cwd=base,check=True)
# Audit before copying distributable files; failed audit leaves previous vendor files intact.
subprocess.run([npm,'audit','--audit-level=high'],cwd=base,check=True)
out = ROOT / 'frontend' / 'public' / 'vendor-map'
out.mkdir(exist_ok=True)
for pkg, files in [('maplibre-gl',['dist/maplibre-gl.js','dist/maplibre-gl.css']),('pmtiles',['dist/pmtiles.js'])]:
    for f in files:
        shutil.copy2(base/'node_modules'/pkg/f,out/Path(f).name)
    for license in (base/'node_modules'/pkg).glob('LICENSE*'):
        shutil.copy2(license,out/f'{pkg}-{license.name}')
print('Local vector renderer installed. Restart frontend; choose GPU map in Command map.')
