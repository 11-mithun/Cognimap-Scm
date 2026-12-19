"""Dataset lifecycle and stale-revision regression tests (no external services)."""
import json
import pytest
from fastapi import HTTPException
from starlette.requests import Request
from models.tables import Pack, Job
from services.dataset import state
from workers import jobs as J
from deps import active_pack


def request(rev=None):
    return Request({"type":"http","method":"GET","path":"/api/network/nodes","headers": [(b"x-pack-revision",rev.encode())] if rev else []})


def test_dataset_state_and_stale_revision(db):
    with db.session_scope() as s:
        s.add(Pack(name="bosch", size="small", seed=11));s.flush()
        st=state(s);assert st["pack"]["name"]=="bosch" and not st["busy"]
        assert active_pack(request(st["revision"]),s).name=="bosch"
        with pytest.raises(HTTPException) as err:active_pack(request("old"),s)
        assert err.value.status_code==409
    jid=J.enqueue("pack.swap",{"name":"hitachi"})
    with db.session_scope() as s:
        assert state(s)["busy"] and state(s)["job"]["id"]==jid
        with pytest.raises(HTTPException) as err:active_pack(request(),s)
        assert err.value.status_code==409
    with pytest.raises(J.BusyDatasetJob):J.enqueue("ml.train")
    with db.session_scope() as s:
        s.get(Job,jid).status="failed"
    with db.session_scope() as s:
        assert not state(s)["busy"] and state(s)["job"]["status"]=="failed"


def test_ensure_pack_honors_seed_and_size(db,tmp_path,monkeypatch):
    from services import packs
    from simulator import generate, validate
    d=tmp_path/"bosch";d.mkdir();(d/"manifest.json").write_text(json.dumps({"company":"bosch","seed":42,"size":"small"}))
    monkeypatch.setattr(packs,"pack_dir",lambda _:d)
    monkeypatch.setattr(packs,"set_progress",lambda *a,**kw:None)
    monkeypatch.setattr(validate,"validate_pack",lambda _:[])
    calls=[]
    def fake(name,seed,size):
        calls.append((name,seed,size));(d/"manifest.json").write_text(json.dumps({"company":name,"seed":seed,"size":size}));return d
    monkeypatch.setattr(generate,"generate",fake)
    assert packs.ensure_pack({"name":"bosch","seed":17,"size":"medium"},1)==d
    assert calls==[("bosch",17,"medium")]
    assert packs.ensure_pack({"name":"bosch","seed":17,"size":"medium"},1)==d and len(calls)==1
    with pytest.raises(ValueError,match="unknown company"):packs.ensure_pack({"name":"missing"},1)


def test_switch_publishes_only_after_training(db,monkeypatch,tmp_path):
    from services import packs
    from simulator import loader
    from services import dataset
    monkeypatch.setattr(dataset,"backup_before_switch",lambda *a:None)
    seen=[]
    monkeypatch.setattr(packs,"ensure_pack",lambda *a:tmp_path)
    monkeypatch.setattr(loader,"load_pack",lambda *a,**k:(seen.append("loaded") or 1))
    monkeypatch.setattr(packs,"train_and_score",lambda *a:(seen.append("trained") or "Ready"))
    monkeypatch.setattr(packs,"set_progress",lambda *a,**k:None)
    monkeypatch.setattr(packs.broker,"publish",lambda event,*a:seen.append(event))
    packs.h_swap(1,{"name":"bosch","size":"small"})
    assert seen==["loaded","trained","pack.changed"]


def test_status_endpoint_and_rbac(db):
    pytest.importorskip("slowapi")
    pytest.importorskip("apscheduler")
    from app import create_app
    from cli import upsert
    from fastapi.testclient import TestClient
    upsert("v@test.local","long-password-123","viewer")
    upsert("a@test.local","long-password-123","admin")
    with db.session_scope() as s:s.add(Pack(name="daimler",size="small"))
    app=create_app(start_background=False)
    for email,role in [("v@test.local","viewer"),("a@test.local","admin")]:
        c=TestClient(app);r=c.post("/api/auth/login",json={"email":email,"password":"long-password-123"});assert r.status_code==200,r.text
        c.headers["X-CSRF-Token"]=c.cookies.get("csrf_token")
        r=c.get("/api/datasets/status");assert r.status_code==200,r.text
        assert r.json()["pack"]["name"]=="daimler"
        r=c.post("/api/admin/packs/swap",json={"name":"bosch","size":"medium","seed":17})
        assert r.status_code==(403 if role=="viewer" else 200),r.text
        if role=="admin":
            assert c.get("/api/datasets/status").json()["busy"]
            assert c.get("/api/network/nodes").status_code==409
            assert c.post("/api/admin/packs/swap",json={"name":"flex"}).status_code==409


def test_raster_mbtiles_reads_tms_and_rejects_invalid(tmp_path):
    import sqlite3
    from services.map_tiles import raster_tile
    p=tmp_path/"sample.mbtiles"; raw=b"\x89PNG\r\n\x1a\nexample"
    with sqlite3.connect(p) as c:
        c.execute("CREATE TABLE tiles (zoom_level int,tile_column int,tile_row int,tile_data blob)")
        c.execute("INSERT INTO tiles VALUES (2,1,3,?)",(raw,))
    assert raster_tile(p,2,1,0)==(raw,"image/png")
    assert raster_tile(p,2,1,3) is None
    assert raster_tile(p,2,4,0) is None
    assert raster_tile(p,20,1,1) is None


def test_consistent_backup(db,tmp_path,monkeypatch):
    import sqlite3
    from config import get_settings
    from services.dataset import backup_before_switch
    monkeypatch.setenv("DATA_DIR",str(tmp_path));get_settings.cache_clear()
    try:
        with db.session_scope() as s:s.add(Pack(name="bosch"))
        path=backup_before_switch(7)
        assert path.is_file()
        with sqlite3.connect(path) as c:
            assert c.execute("select name from packs").fetchone()[0]=="bosch"
            assert c.execute("pragma integrity_check").fetchone()[0]=="ok"
    finally:get_settings.cache_clear()
