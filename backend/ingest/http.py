"""Polite HTTP: per-host throttle, exponential backoff, response cache in geocode_cache (key/value)."""
from __future__ import annotations
import hashlib, threading, time
from datetime import timedelta
import httpx
from sqlalchemy import select
from config import get_settings
from database import session_scope
from models.tables import FeedStatus, GeocodeCache, utcnow

_locks: dict[str, tuple[threading.Lock, list]] = {}
MIN_GAP = {"nominatim.openstreetmap.org": 1.1, "overpass-api.de": 2.0, "router.project-osrm.org": 1.1, "api.open-meteo.com": 0.3, "api.gdeltproject.org": 5.0}
_transport = None  # tests may inject httpx.MockTransport


def set_transport(t):
    global _transport
    _transport = t


def _throttle(host: str):
    lk, last = _locks.setdefault(host, (threading.Lock(), [0.0]))
    with lk:
        gap = MIN_GAP.get(host, 0.2); time.sleep(max(0.0, gap - (time.time() - last[0]))); last[0] = time.time()


def cached_get(url: str, params: dict | None = None, ttl_h: float = 24, retries: int = 3, as_text=False):
    key = hashlib.sha256((url + repr(sorted((params or {}).items()))).encode()).hexdigest()
    with session_scope() as s:
        c = s.scalar(select(GeocodeCache).where(GeocodeCache.key == key))
        if c and c.fetched_at > utcnow() - timedelta(hours=ttl_h) and c.result is not None:
            return c.result.get("v")
    host = httpx.URL(url).host; err = None
    for i in range(retries):
        try:
            _throttle(host)
            with httpx.Client(transport=_transport, timeout=15, headers={"User-Agent": get_settings().nominatim_ua}) as cl:
                r = cl.get(url, params=params); r.raise_for_status()
                v = r.text if as_text else r.json()
            with session_scope() as s:
                row = s.scalar(select(GeocodeCache).where(GeocodeCache.key == key))
                if row: row.result, row.fetched_at = {"v": v}, utcnow()
                else: s.add(GeocodeCache(key=key, result={"v": v}))
            return v
        except Exception as e:  # noqa: BLE001
            err = e; time.sleep(min(2 ** i, 8) * 0.3)
    with session_scope() as s:  # stale cache beats nothing
        c = s.scalar(select(GeocodeCache).where(GeocodeCache.key == key))
        if c and c.result: return c.result.get("v")
    raise ConnectionError(f"{host}: {err}")


def set_feed(feed: str, ok: bool, detail: str = ""):
    with session_scope() as s:
        f = s.scalar(select(FeedStatus).where(FeedStatus.feed == feed))
        if not f: f = FeedStatus(feed=feed); s.add(f)
        f.ok, f.last_fetch, f.detail = ok, utcnow(), detail[:200]


def download_bytes(url: str, name: str, ttl_h: float = 24 * 7, retries: int = 3) -> bytes:
    """Binary download cached on disk (data/cache/<name>); sends a User-Agent (some CDNs reject bare requests). Falls back to a stale copy."""
    from pathlib import Path
    f = Path(get_settings().data_dir) / "cache" / name; f.parent.mkdir(parents=True, exist_ok=True)
    if f.exists() and time.time() - f.stat().st_mtime < ttl_h * 3600: return f.read_bytes()
    host = httpx.URL(url).host; err = None
    for i in range(retries):
        try:
            _throttle(host)
            with httpx.Client(transport=_transport, timeout=60, follow_redirects=True, headers={"User-Agent": get_settings().nominatim_ua}) as cl:
                r = cl.get(url); r.raise_for_status(); f.write_bytes(r.content); return r.content
        except Exception as e:  # noqa: BLE001
            err = e; time.sleep(min(2 ** i, 8) * 0.3)
    if f.exists(): return f.read_bytes()
    raise ConnectionError(f"{host}: {err}")
