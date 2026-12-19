from __future__ import annotations
from ingest.http import cached_get


def geocode(q: str) -> dict:
    try:
        r = cached_get("https://nominatim.openstreetmap.org/search", {"q": q, "format": "jsonv2", "countrycodes": "in", "limit": 5}, ttl_h=24 * 30)
        return {"offline": False, "results": [{"name": x["display_name"], "lat": float(x["lat"]), "lon": float(x["lon"]), "type": x.get("type")} for x in r]}
    except ConnectionError as e:
        return {"offline": True, "results": [], "message": f"geocoder unreachable ({e}); cached results only"}
