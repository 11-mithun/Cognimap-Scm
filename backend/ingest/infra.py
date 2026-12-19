"""Infrastructure ingest: refine seed coordinates via cached Nominatim, load OurAirports/Overpass/DataMeet into infra_features + R-Tree."""
from __future__ import annotations
import csv, io, json
import pandas as pd
from sqlalchemy import delete, select, text
from config import ROOT
from database import get_engine, session_scope
from ingest.http import cached_get, set_feed
from ingest.geocode import geocode
from models.tables import InfraFeature, Location
from simulator.common import haversine_km

REVIEW_KM = 5.0


def refine_locations(pack_id: int, limit: int | None = None) -> dict:
    """Geocode each seed row's geocode_query (1 req/s, cached). Writes refined_lat/lon; flags >5 km disagreements for review."""
    seeds = pd.read_csv(ROOT / "data" / "seeds" / "locations.csv").set_index("id")
    done = flagged = failed = 0
    with session_scope() as s:
        locs = s.scalars(select(Location).where(Location.pack_id == pack_id, Location.code.in_(list(seeds.index)))).all()
        for l in locs[:limit]:
            q = seeds.geocode_query.get(l.code)
            if not isinstance(q, str): continue
            r = geocode(q)
            if r["offline"] or not r["results"]: failed += 1; continue
            top = r["results"][0]; l.refined_lat, l.refined_lon = top["lat"], top["lon"]; done += 1
            if float(haversine_km(l.lat, l.lon, top["lat"], top["lon"])) > REVIEW_KM: l.needs_review = True; flagged += 1
    set_feed("nominatim", failed == 0 and done > 0, f"refined {done}, flagged {flagged}, failed {failed}")
    return {"refined": done, "flagged_for_review": flagged, "failed": failed}


def _add(s, kind, name, code, props, geom, bbox):
    f = InfraFeature(kind=kind, name=name, code=code, props=props, geometry=geom, minx=bbox[0], miny=bbox[1], maxx=bbox[2], maxy=bbox[3]); s.add(f); s.flush()
    s.execute(text("INSERT INTO infra_rtree(id,minx,maxx,miny,maxy) VALUES (:i,:a,:b,:c,:d)"), dict(i=f.id, a=bbox[0], b=bbox[2], c=bbox[1], d=bbox[3]))


def ingest_airports(limit=3000) -> int:
    try:
        t = cached_get("https://davidmegginson.github.io/ourairports-data/airports.csv", ttl_h=24 * 30, as_text=True)
    except ConnectionError as e:
        set_feed("ourairports", False, str(e)); return 0
    n = 0
    with session_scope() as s:
        s.execute(text("DELETE FROM infra_rtree WHERE id IN (SELECT id FROM infra_features WHERE kind='airport')")); s.execute(delete(InfraFeature).where(InfraFeature.kind == "airport"))
        for r in csv.DictReader(io.StringIO(t)):
            if r["iso_country"] != "IN" or r["type"] not in ("large_airport", "medium_airport", "small_airport"): continue
            lat, lon = float(r["latitude_deg"]), float(r["longitude_deg"]); _add(s, "airport", r["name"], r["iata_code"] or r["ident"], {"type": r["type"]}, {"type": "Point", "coordinates": [lon, lat]}, (lon, lat, lon, lat)); n += 1
            if n >= limit: break
    set_feed("ourairports", True, f"{n} airports"); return n


def ingest_overpass(kind: str, bbox: tuple[float, float, float, float]) -> int:
    """kind: road|rail. bbox = (south, west, north, east); keep requests small (state/corridor sized)."""
    flt = {"road": '["highway"~"motorway|trunk"]', "rail": '["railway"="rail"]'}[kind]
    q = f'[out:json][timeout:60];way{flt}({bbox[0]},{bbox[1]},{bbox[2]},{bbox[3]});out geom;'
    try:
        j = cached_get("https://overpass-api.de/api/interpreter", {"data": q}, ttl_h=24 * 14)
    except ConnectionError as e:
        set_feed("overpass", False, str(e)); return 0
    n = 0
    with session_scope() as s:
        for w in j.get("elements", []):
            g = w.get("geometry") or []
            if len(g) < 2: continue
            xs, ys = [p["lon"] for p in g], [p["lat"] for p in g]
            _add(s, kind, (w.get("tags") or {}).get("name"), (w.get("tags") or {}).get("ref"), {"osm_id": w["id"]}, {"type": "LineString", "coordinates": [[p["lon"], p["lat"]] for p in g]}, (min(xs), min(ys), max(xs), max(ys))); n += 1
    set_feed("overpass", True, f"{n} {kind} ways"); return n


def ingest_boundaries(url: str) -> int:
    """Official state boundaries (DataMeet GeoJSON URL passed in by the admin; the file is large, so it is fetched on demand, never committed)."""
    try:
        j = cached_get(url, ttl_h=24 * 90)
    except ConnectionError as e:
        set_feed("boundaries", False, str(e)); return 0
    n = 0
    with session_scope() as s:
        s.execute(text("DELETE FROM infra_rtree WHERE id IN (SELECT id FROM infra_features WHERE kind='boundary')")); s.execute(delete(InfraFeature).where(InfraFeature.kind == "boundary"))
        for f in j.get("features", []):
            g = f["geometry"]; coords = json.dumps(g)
            import re
            nums = [float(x) for x in re.findall(r"-?\d+\.\d+", coords)]; xs, ys = nums[0::2], nums[1::2]
            _add(s, "boundary", (f["properties"] or {}).get("NAME_1") or (f["properties"] or {}).get("ST_NM"), None, {k: v for k, v in (f["properties"] or {}).items() if isinstance(v, (str, int, float))}, g, (min(xs), min(ys), max(xs), max(ys))); n += 1
    set_feed("boundaries", True, f"{n} features"); return n


def features(kind: str, bbox: str | None, limit: int = 500) -> dict:
    """GeoJSON FeatureCollection from the R-Tree; ports/airports/rail nodes fall back to seeded locations when infra is not ingested."""
    with get_engine().connect() as c:
        if bbox:
            w, s_, e, n = map(float, bbox.split(","))
            rows = c.execute(text("SELECT f.id,f.name,f.code,f.props,f.geometry FROM infra_rtree r JOIN infra_features f ON f.id=r.id WHERE f.kind=:k AND r.maxx>=:w AND r.minx<=:e AND r.maxy>=:s AND r.miny<=:n LIMIT :l"), dict(k=kind, w=w, s=s_, e=e, n=n, l=limit)).all()
        else:
            rows = c.execute(text("SELECT id,name,code,props,geometry FROM infra_features WHERE kind=:k LIMIT :l"), dict(k=kind, l=limit)).all()
        feats = [{"type": "Feature", "id": r[0], "properties": {"name": r[1], "code": r[2], **(json.loads(r[3]) if isinstance(r[3], str) and r[3] else {})}, "geometry": json.loads(r[4]) if isinstance(r[4], str) else r[4]} for r in rows]
        if not feats and kind in ("airport", "port", "rail_node"):
            for r in c.execute(text("SELECT id,name,code,coalesce(refined_lat,lat),coalesce(refined_lon,lon) FROM locations WHERE type=:k LIMIT :l"), dict(k=kind, l=limit)):
                feats.append({"type": "Feature", "id": r[0], "properties": {"name": r[1], "code": r[2], "source": "seed"}, "geometry": {"type": "Point", "coordinates": [r[4], r[3]]}})
    return {"type": "FeatureCollection", "features": feats}
