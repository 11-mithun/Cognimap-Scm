"""Live free feeds: Open-Meteo, GDELT, World Bank Pink Sheet, UN Comtrade preview. Each degrades gracefully and records FeedStatus."""
from __future__ import annotations
import io, re
import pandas as pd
from sqlalchemy import select
from database import session_scope
from ingest.http import cached_get, set_feed
from models.tables import CommoditySeries, Event, Location, Pack, utcnow


def open_meteo(pack_id: int, max_points: int = 12) -> int:
    with session_scope() as s:
        locs = s.scalars(select(Location).where(Location.pack_id == pack_id, Location.type.in_(["plant", "port", "warehouse"])).limit(max_points)).all()
        pts = [(l.id, l.lat, l.lon, l.name) for l in locs]
    n = 0
    for lid, lat, lon, name in pts:
        try:
            j = cached_get("https://api.open-meteo.com/v1/forecast", {"latitude": round(lat, 2), "longitude": round(lon, 2), "daily": "precipitation_sum,wind_speed_10m_max", "forecast_days": 3, "timezone": "auto"}, ttl_h=1)
        except ConnectionError as e:
            set_feed("open-meteo", False, str(e)); return n
        d = j["daily"]; rain = max(d["precipitation_sum"] or [0]); wind = max(d["wind_speed_10m_max"] or [0])
        sev = min(1.0, rain / 120.0 + max(0, wind - 40) / 80.0)
        with session_scope() as s:
            s.add(Event(pack_id=pack_id, kind="weather", location_id=lid, lat=lat, lon=lon, severity=sev, text=f"3-day max rain {rain:.0f} mm, wind {wind:.0f} km/h near {name}", source_metadata={"source": "open-meteo"})); n += 1
    set_feed("open-meteo", True, f"{n} points"); return n


def gdelt(pack_id: int, query: str = "(supply chain OR port OR flood OR strike OR shortage) india") -> int:
    """GDELT DOC 2.0 ArtList. Fields returned by the API: url, title, seendate, domain, language, sourcecountry (no tone in this mode, so tone stays NULL).
    The API answers HTTP 429 unless requests are 5 s apart (enforced in ingest.http.MIN_GAP)."""
    try:
        j = cached_get("https://api.gdeltproject.org/api/v2/doc/doc", {"query": query, "mode": "ArtList", "maxrecords": 50, "format": "json", "sort": "datedesc", "timespan": "1d"}, ttl_h=1)
    except ConnectionError as e:
        set_feed("gdelt", False, str(e)); return 0
    n = 0
    with session_scope() as s:
        seen = {(e.source_metadata or {}).get("url") for e in s.scalars(select(Event).where(Event.pack_id == pack_id, Event.kind == "news").order_by(Event.id.desc()).limit(500))}
        for a in (j.get("articles") or []) if isinstance(j, dict) else []:
            if a.get("url") in seen: continue
            try: ts = pd.to_datetime(a.get("seendate"), format="%Y%m%dT%H%M%SZ", errors="coerce")
            except Exception: ts = pd.NaT  # noqa: BLE001
            ts = utcnow() if pd.isna(ts) else ts.to_pydatetime()
            s.add(Event(pack_id=pack_id, kind="news", text=(a.get("title") or "")[:400], tone=None, severity=0.0, ts=ts, source_metadata={"source": "gdelt", "url": a.get("url"), "domain": a.get("domain"), "language": a.get("language"), "sourcecountry": a.get("sourcecountry")})); n += 1
    set_feed("gdelt", True, f"{n} new articles"); return n


PINK_PAGE = "https://www.worldbank.org/en/research/commodity-markets"
_PINK_RE = re.compile(r"https://thedocs\.worldbank\.org/en/doc/[^\"'\s>]+?/CMO-Historical-Data-Monthly\.xlsx")


def pink_sheet_url() -> str:
    """The monthly workbook lives at a rotating document-ID path; discover it from the commodity-markets page."""
    page = cached_get(PINK_PAGE, ttl_h=24, as_text=True)
    m = _PINK_RE.search(page)
    if not m: raise ConnectionError("Pink Sheet link not found on the World Bank page (layout changed or JS-rendered); pass the .xlsx URL explicitly")
    return m.group(0)


def parse_pink(xlsx: bytes, since: str = "2015-01") -> list[tuple[str, pd.Timestamp, float]]:
    """Sheet 'Monthly Prices': a names row, a units row, then rows starting with 'YYYYMmm' and '..' for missing values."""
    df = pd.read_excel(io.BytesIO(xlsx), sheet_name="Monthly Prices", header=None, dtype=object)
    first = next((i for i in range(len(df)) if re.fullmatch(r"\d{4}M\d{2}", str(df.iat[i, 0]).strip())), None)
    if first is None: raise ValueError("unrecognised Pink Sheet layout: no YYYYMmm rows")
    hdr = None
    for i in range(first - 1, -1, -1):
        row = df.iloc[i].dropna().astype(str)
        if len(row) >= 10 and (row.str.startswith("(").mean() < 0.5): hdr = i; break
    if hdr is None: raise ValueError("unrecognised Pink Sheet layout: no names row")
    names = {j: str(df.iat[hdr, j]).strip().lower()[:32] for j in range(1, df.shape[1]) if pd.notna(df.iat[hdr, j])}
    cut = pd.Timestamp(since + "-01"); out = []
    for i in range(first, len(df)):
        lab = str(df.iat[i, 0]).strip()
        if not re.fullmatch(r"\d{4}M\d{2}", lab): continue
        d = pd.Timestamp(year=int(lab[:4]), month=int(lab[5:]), day=1)
        if d < cut: continue
        for j, n in names.items():
            v = pd.to_numeric(df.iat[i, j], errors="coerce")
            if pd.notna(v): out.append((n, d, float(v)))
    return out


def worldbank_pink(url: str | None = None, since: str = "2015-01") -> int:
    """World Bank Pink Sheet monthly nominal USD prices -> commodity_series (pack_id NULL = global reference; models still train on the pack's simulated series)."""
    from ingest.http import download_bytes
    from sqlalchemy import delete
    try:
        data = download_bytes(url or pink_sheet_url(), "pink_monthly.xlsx")
        rows = parse_pink(data, since)
    except (ConnectionError, ValueError, KeyError) as e:
        set_feed("worldbank", False, str(e)); return 0
    with session_scope() as s:
        s.execute(delete(CommoditySeries).where(CommoditySeries.pack_id.is_(None), CommoditySeries.source == "worldbank-pink-sheet"))
        s.execute(CommoditySeries.__table__.insert(), [dict(key=n, date=d, value=v, unit="USD (nominal)", source="worldbank-pink-sheet", pack_id=None) for n, d, v in rows])
    set_feed("worldbank", True, f"{len(rows)} points"); return len(rows)


def comtrade_preview(reporter="699", partner="0", hs="7208") -> int:
    try:
        j = cached_get("https://comtradeapi.un.org/public/v1/preview/C/A/HS", {"reporterCode": reporter, "period": "2023", "partnerCode": partner, "cmdCode": hs, "flowCode": "M"}, ttl_h=24 * 30)
    except ConnectionError as e:
        set_feed("comtrade", False, str(e)); return 0
    set_feed("comtrade", True, f"{len(j.get('data', []))} rows"); return len(j.get("data", []))


def run_all(pack_id: int) -> dict:
    return {"open_meteo": open_meteo(pack_id), "gdelt": gdelt(pack_id), "worldbank": worldbank_pink(), "comtrade": comtrade_preview()}
