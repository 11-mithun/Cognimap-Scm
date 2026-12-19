from __future__ import annotations
import hashlib
import math
import numpy as np

INDIA_BOUNDS = (6.0, 37.5, 68.0, 98.0)  # lat_min, lat_max, lon_min, lon_max


def haversine_km(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 6371.0088 * 2 * np.arcsin(np.sqrt(a))


def jitter_latlon(rng, lat, lon, radius_km):
    """Gaussian jitter (sd = radius/2) in km, returned as lat/lon."""
    dx, dy = rng.normal(0, radius_km / 2, 2)
    return lat + dy / 111.0, lon + dx / (111.0 * max(math.cos(math.radians(lat)), 0.2))


def in_india(lat, lon) -> bool:
    return INDIA_BOUNDS[0] <= lat <= INDIA_BOUNDS[1] and INDIA_BOUNDS[2] <= lon <= INDIA_BOUNDS[3]


def sha256_file(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def ou_series(rng, n, start, theta, sigma, jump_p, jump):
    """Mean-reverting log process with jumps; returns level series (start-anchored)."""
    x = np.zeros(n)
    eps = rng.normal(0, sigma, n)
    jumps = (rng.random(n) < jump_p) * rng.normal(0, jump, n)
    for i in range(1, n):
        x[i] = x[i - 1] - theta * x[i - 1] + eps[i] + jumps[i]
    return start * np.exp(x)
