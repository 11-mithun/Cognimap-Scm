"""Optional owner-run build step for a local, indicative Natural Earth admin-1 overlay.

Usage: python tools/prepare_basemap.py path/to/ne_10m_admin_1_states_provinces.geojson
Requires Shapely (already a backend dependency). No runtime network requests.
"""
from pathlib import Path
import argparse
import json
from shapely.geometry import shape, mapping

ROOT = Path(__file__).resolve().parents[1]


def build(source: Path, tolerance: float = .025):
    original = json.loads(source.read_text(encoding='utf-8'))
    out = []
    for f in original['features']:
        p = f.get('properties', {})
        if str(p.get('adm0_a3', p.get('ADM0_A3', ''))).upper() != 'IND':
            continue
        geometry = shape(f['geometry']).simplify(tolerance, preserve_topology=True)
        if geometry.is_empty or geometry.geom_type not in ('Polygon', 'MultiPolygon'):
            continue
        name = p.get('name_en') or p.get('name') or p.get('NAME') or 'Administrative area'
        out.append({'type':'Feature','properties':{'name':str(name)},'geometry':mapping(geometry)})
    if len(out) < 25:
        raise ValueError(f'Only {len(out)} India admin-1 polygons found; check the source and scale.')
    text = json.dumps({'type':'FeatureCollection','features':out},separators=(',',':'),ensure_ascii=False)
    if len(text.encode()) > 400_000:
        raise ValueError('Overlay exceeds 400 KB; increase --tolerance and inspect the result.')
    return text, len(out)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path)
    parser.add_argument('--tolerance',type=float,default=.025)
    args=parser.parse_args()
    if not 0 < args.tolerance <= .2:
        parser.error('--tolerance must be > 0 and <= .2 degrees')
    text,count=build(args.source,args.tolerance)
    target=ROOT/'frontend/public/geo/india-admin1.geojson'
    target.write_text(text,encoding='utf-8')
    (ROOT/'frontend/lib/localStates.ts').write_text('export const LOCAL_STATES = true;\n',encoding='utf-8')
    print(f'{count} indicative admin-1 polygons, {len(text.encode())} bytes: {target}')
    print('Review boundary representation before distribution. Rebuild/restart the frontend.')


if __name__=='__main__':
    main()
