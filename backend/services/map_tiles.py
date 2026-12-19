"""Serve owner-supplied raster MBTiles locally without a tile server or extra dependencies.

Only a fixed configured file is accessible. MBTiles raster coordinates use TMS Y.
No tile harvesting or third-party downloads are performed.
"""
from __future__ import annotations
import sqlite3
from contextlib import closing
from pathlib import Path
from config import get_settings


def tile_path() -> Path:
    return Path(get_settings().data_dir) / "maps" / "india.mbtiles"


def raster_tile(path: Path, z: int, x: int, y: int) -> tuple[bytes, str] | None:
    if not 0 <= z <= 19 or not 0 <= x < 2**z or not 0 <= y < 2**z or not path.is_file():
        return None
    # as_uri handles Windows paths and escaped characters.
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=2)) as conn:
        row = conn.execute("SELECT tile_data FROM tiles WHERE zoom_level=? AND tile_column=? AND tile_row=? LIMIT 1", (z, x, (2**z - 1) - y)).fetchone()
    if not row or not isinstance(row[0], bytes) or len(row[0]) > 2_000_000:
        return None
    raw = row[0]
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return raw, "image/png"
    if raw.startswith(b"\xff\xd8\xff"):
        return raw, "image/jpeg"
    if raw.startswith(b"RIFF") and raw[8:12] == b"WEBP":
        return raw, "image/webp"
    return None  # vector/PBF archives need a vector renderer, never pretend they are raster
