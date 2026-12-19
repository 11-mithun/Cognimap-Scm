import json, httpx, pytest
from fastapi.testclient import TestClient
from tests.test_api import client, login  # noqa: F401  (fixtures)


def _mock(handler):
    from ingest import http
    http.set_transport(httpx.MockTransport(handler)); return http


def test_open_meteo_gdelt_cache_and_backoff(db, small_pack):
    from simulator.loader import load_pack
    pid = load_pack(small_pack["daimler"])
    calls = {"n": 0}
    def h(req):
        calls["n"] += 1
        if "open-meteo" in req.url.host: return httpx.Response(200, json={"daily": {"precipitation_sum": [10, 80, 5], "wind_speed_10m_max": [20, 55, 10]}})
        if "gdelt" in req.url.host: return httpx.Response(200, json={"articles": [{"title": "Port strike", "tone": -4.2, "url": "http://x", "domain": "x"}]})
        return httpx.Response(500)
    http = _mock(h)
    from ingest import feeds
    try:
        assert feeds.open_meteo(pid, max_points=2) == 2
        n1 = calls["n"]; feeds.open_meteo(pid, max_points=2); assert calls["n"] == n1           # second call served from cache
        assert feeds.gdelt(pid) == 1
        from ml import data as D
        assert D.q("select ok from feed_status where feed='open-meteo'").ok[0] == 1
        assert (D.q("select max(severity) s from events where kind='weather' and source_metadata like '%open-meteo%'").s[0] or 0) > 0
    finally: http.set_transport(None)


def test_feeds_degrade_offline(db, small_pack):
    from simulator.loader import load_pack
    pid = load_pack(small_pack["daimler"])
    http = _mock(lambda req: httpx.Response(503))
    from ingest import feeds
    import ingest.http as ih; ih.time.sleep = lambda *_: None
    try:
        assert feeds.gdelt(pid) == 0
        from ml import data as D
        assert D.q("select ok from feed_status where feed='gdelt'").ok[0] == 0
    finally: http.set_transport(None)


def test_geocode_refine_flags_far_rows(db, small_pack):
    from simulator.loader import load_pack
    pid = load_pack(small_pack["daimler"])
    def h(req): return httpx.Response(200, json=[{"display_name": "Somewhere", "lat": "20.0", "lon": "78.0", "type": "x"}])
    http = _mock(h)
    from ingest import infra
    try:
        r = infra.refine_locations(pid, limit=3)
        assert r["refined"] == 3 and r["flagged_for_review"] >= 1
    finally: http.set_transport(None)


def test_infra_features_fallback_to_seed_airports(db, small_pack):
    from simulator.loader import load_pack
    load_pack(small_pack["daimler"])
    from ingest.infra import features
    fc = features("airport", None); assert fc["type"] == "FeatureCollection"
    assert all(f["geometry"]["type"] == "Point" for f in fc["features"])


def test_swap_through_all_company_packs_with_retrain(client):
    from workers import jobs as J
    from services.events import broker
    c = login(client, "admin"); seen = []
    orig = broker.publish; broker.publish = lambda t, d=None: (seen.append(t), orig(t, d))[1]
    try:
        for name in ("hitachi", "bosch", "zoho", "lnt", "valeo", "flex", "daimler"):
            jid = c.post("/api/admin/packs/swap", json={"name": name, "seed": 11, "size": "small", "retrain": True}).json()["job_id"]; J.drain()
            job = c.get(f"/api/admin/jobs/{jid}").json(); assert job["status"] == "done", job
            m = c.get("/api/meta").json(); assert m["name"] == name and m["counts"]["suppliers"] > 10
            for path in ("/api/network/nodes", "/api/risk/summary", "/api/compliance/matrix", "/api/sourcing/vendors", "/api/inventory/health", "/api/carbon/summary", "/api/mro/assets"):
                r = c.get(path); assert r.status_code == 200, (name, path, r.text[:150])
            nodes = c.get("/api/network/nodes").json(); assert len(nodes) > 15
            models = c.get("/api/models").json(); assert len(models) >= 10
    finally: broker.publish = orig
    assert seen.count("pack.changed") == 7 and "risk.updated" in seen


def test_ingest_job_offline_is_graceful(client):
    from workers import jobs as J
    import ingest.http as ih; ih.time.sleep = lambda *_: None
    http = _mock(lambda req: httpx.Response(503))
    try:
        c = login(client, "admin"); jid = c.post("/api/admin/ingest", json={"task": "airports"}).json()["job_id"]; J.drain()
        assert c.get(f"/api/admin/jobs/{jid}").json()["status"] == "done"
        assert c.post("/api/admin/ingest", json={"task": "boundaries", "args": ["http://x"]}).status_code == 422
        assert c.post("/api/admin/ingest", json={"task": "rm -rf"}).status_code == 422
    finally: http.set_transport(None)


def _fake_pink_xlsx():
    import io, openpyxl
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = "Monthly Prices"
    ws.append(["World Bank Commodity Price Data (The Pink Sheet)"]); ws.append(["Monthly prices in nominal US dollars"]); ws.append(["Updated on February 03, 2026"])
    ws.append([None, "Crude oil, average", "Aluminum", "Copper", "Iron ore, cfr spot", "Rubber, TSR20", "Gold", "Silver", "Zinc", "Lead", "Nickel", "Tin"])
    ws.append([None, "($/bbl)", "($/mt)", "($/mt)", "($/dmtu)", "($/kg)", "($/toz)", "($/toz)", "($/mt)", "($/mt)", "($/mt)", "($/mt)"])
    for y, m, v in [(2014, 12, 60.0), (2025, 1, 78.5), (2025, 2, 76.0), (2025, 3, "..")]:
        ws.append([f"{y}M{m:02d}", v, 2500, 9000, 105, 1.7, 2700, 31, 2800, 2000, 15000, 30000])
    b = io.BytesIO(); wb.save(b); return b.getvalue()


def test_worldbank_pink_sheet_discovery_and_parse(db, tmp_path, monkeypatch):
    from config import get_settings
    monkeypatch.setenv("DATA_DIR", str(tmp_path)); get_settings.cache_clear()
    xl = _fake_pink_xlsx()
    link = "https://thedocs.worldbank.org/en/doc/abc123-0050012026/related/CMO-Historical-Data-Monthly.xlsx"
    def h(req):
        if req.url.host == "www.worldbank.org": return httpx.Response(200, text=f'<a href="{link}">Monthly prices (xlsx)</a>')
        if str(req.url) == link: return httpx.Response(200, content=xl)
        return httpx.Response(404)
    http = _mock(h)
    from ingest import feeds
    try:
        assert feeds.pink_sheet_url() == link
        n = feeds.worldbank_pink()
        assert n == 11 + 11 + 10     # 2014 row is before `since`; the "..” row loses only the crude value
        from ml import data as D
        d = D.q("select key, value from commodity_series where source='worldbank-pink-sheet' and key='crude oil, average' order by date")
        assert d.value.tolist() == [78.5, 76.0] or d.value.tolist()[:2] == [78.5, 76.0]
        assert D.q("select ok from feed_status where feed='worldbank'").ok[0] == 1
    finally: http.set_transport(None); get_settings.cache_clear()


def test_worldbank_pink_sheet_bad_layout_is_graceful(db, tmp_path, monkeypatch):
    from config import get_settings
    monkeypatch.setenv("DATA_DIR", str(tmp_path)); get_settings.cache_clear()
    import ingest.http as ih; ih.time.sleep = lambda *_: None
    http = _mock(lambda req: httpx.Response(200, text="<html>no links</html>"))
    from ingest import feeds
    try:
        assert feeds.worldbank_pink() == 0
        from ml import data as D
        assert D.q("select ok from feed_status where feed='worldbank'").ok[0] == 0
    finally: http.set_transport(None); get_settings.cache_clear()
