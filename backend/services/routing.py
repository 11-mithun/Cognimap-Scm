"""Routing: road via cached/throttled OSRM (fallback: great-circle x learned detour ratio, flagged approximate); rail/sea/air modelled; durations from data/policy/modal_speeds.csv."""
from __future__ import annotations
import hashlib, json, math, threading, time
import httpx
from config import get_settings
import numpy as np
from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert
from database import session_scope
from models.tables import Route
from services.params import modal_speeds
from simulator.common import haversine_km

_lock, _last = threading.Lock(), [0.0]
OSRM = "https://router.project-osrm.org"


def great_circle(a, b, n=24):
    (la1, lo1), (la2, lo2) = [tuple(map(math.radians, p)) for p in (a, b)]
    d = 2 * math.asin(math.sqrt(math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2))
    if d < 1e-9: return [[a[1], a[0]], [b[1], b[0]]]
    pts = []
    for i in range(n + 1):
        f = i / n; A, B = math.sin((1 - f) * d) / math.sin(d), math.sin(f * d) / math.sin(d)
        x = A * math.cos(la1) * math.cos(lo1) + B * math.cos(la2) * math.cos(lo2); y = A * math.cos(la1) * math.sin(lo1) + B * math.cos(la2) * math.sin(lo2); z = A * math.sin(la1) + B * math.sin(la2)
        pts.append([math.degrees(math.atan2(y, x)), math.degrees(math.atan2(z, math.sqrt(x * x + y * y)))])
    return pts


def learned_detour() -> float:
    with session_scope() as s:
        rows = s.execute(select(Route.distance_km, Route.origin, Route.dest).where(Route.source == "osrm", Route.mode == "road").limit(500)).all()
    ratios = []
    for d, o, de in rows:
        try:
            (la1, lo1), (la2, lo2) = [tuple(map(float, x.split(","))) for x in (o, de)]
            g = float(haversine_km(la1, lo1, la2, lo2))
            if g > 5: ratios.append(d / g)
        except Exception: pass  # noqa: BLE001
    return float(np.median(ratios)) if len(ratios) >= 5 else 1.28


def _hash(mode, o, d): return hashlib.sha256(f"{mode}|{o}|{d}".encode()).hexdigest()


def route(mode: str, origin: tuple[float, float], dest: tuple[float, float], use_network=True) -> dict:
    o, d = f"{origin[0]:.4f},{origin[1]:.4f}", f"{dest[0]:.4f},{dest[1]:.4f}"; h = _hash(mode, o, d)
    with session_scope() as s:
        r = s.scalar(select(Route).where(Route.hash == h))
        if r and (not r.approximate or not use_network or mode != "road"):
            return {"mode": r.mode, "geometry": r.geometry, "distance_km": r.distance_km, "duration_s": r.duration_s, "source": r.source, "approximate": r.approximate, "cached": True}
    out = None
    if mode == "road" and use_network:
        with _lock:
            time.sleep(max(0, 1.1 - (time.time() - _last[0]))); _last[0] = time.time()
            try:
                resp = httpx.get(f"{get_settings().osrm_url.rstrip(chr(47))}/route/v1/driving/{origin[1]},{origin[0]};{dest[1]},{dest[0]}", params={"overview": "simplified", "geometries": "geojson"}, timeout=4.0, headers={"User-Agent": get_settings().nominatim_ua})
                j = resp.json()["routes"][0]
                out = {"geometry": j["geometry"], "distance_km": j["distance"] / 1000, "duration_s": j["duration"], "source": "osrm", "approximate": False}
            except Exception:  # noqa: BLE001
                out = None
    if out is None:
        gc = float(haversine_km(origin[0], origin[1], dest[0], dest[1]))
        k = {"road": learned_detour(), "rail": 1.2, "sea": 1.15, "air": 1.0}.get(mode, 1.28)
        km = gc * k; sp = modal_speeds()[mode]
        out = {"geometry": {"type": "LineString", "coordinates": great_circle(origin, dest) if mode in ("sea", "air") else [[origin[1], origin[0]], [dest[1], dest[0]]]},
               "distance_km": km, "duration_s": km / sp.mean_kmph * 3600 + sp.handling_hours * 3600, "source": f"modelled-{mode}" if mode != "road" else "approx-greatcircle", "approximate": True}
    with session_scope() as s:
        stmt = insert(Route).values(pack_id=None, mode=mode, origin=o, dest=d, hash=h, **out)
        s.execute(stmt.on_conflict_do_update(index_elements=[Route.hash], set_=out, where=Route.approximate.is_(True)))
    return {"mode": mode, **out, "cached": False}


def point_along(coords: list[list[float]], frac: float) -> tuple[float, float, float]:
    """lat, lon, heading at fraction of polyline length."""
    pts = np.array(coords)
    if len(pts) < 2: return pts[0][1], pts[0][0], 0.0
    seg = haversine_km(pts[:-1, 1], pts[:-1, 0], pts[1:, 1], pts[1:, 0]); cum = np.concatenate([[0], np.cumsum(seg)]); tgt = frac * cum[-1]
    i = int(min(np.searchsorted(cum, tgt, side="right") - 1, len(seg) - 1)); t = (tgt - cum[i]) / max(seg[i], 1e-9)
    lon = pts[i][0] + (pts[i + 1][0] - pts[i][0]) * t; lat = pts[i][1] + (pts[i + 1][1] - pts[i][1]) * t
    hd = math.degrees(math.atan2(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1])) % 360
    return float(lat), float(lon), float(hd)
