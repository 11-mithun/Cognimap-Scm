from __future__ import annotations
import asyncio, json, time
from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException, Request, Response, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select, text
from sqlalchemy.orm import Session
from config import get_settings
from database import get_db, integrity_ok, get_engine
from deps import Principal, active_pack, current_user, require
from models.tables import AuditLog, Dashboard, Job, Pack, User, utcnow, FeedStatus
from services import business as B, packs as PK
from services.events import broker, sse_format
from services.security import ROLES, audit, authenticate, hash_password, issue_refresh, make_access, make_device_token, new_csrf, rotate_refresh
from workers import jobs as J

from ratelimit import limiter, AUTH
router = APIRouter(prefix="/api")


def _cookies(resp: Response, user: User, db: Session, family=None, refresh=None):
    s = get_settings(); kw = dict(httponly=True, secure=s.cookie_secure, samesite=s.cookie_samesite)
    resp.set_cookie("access_token", make_access(user), max_age=s.access_ttl_min * 60, path="/", **kw)
    resp.set_cookie("refresh_token", refresh or issue_refresh(db, user, family), max_age=s.refresh_ttl_days * 86400, path="/api/auth", **kw)
    resp.set_cookie("csrf_token", new_csrf(), max_age=s.refresh_ttl_days * 86400, path="/", httponly=False, secure=s.cookie_secure, samesite=s.cookie_samesite)


class LoginIn(BaseModel):
    email: str = Field(max_length=160); password: str = Field(min_length=1, max_length=200)


@router.post("/auth/login")
@limiter.limit(AUTH)
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    u, st = authenticate(db, body.email, body.password)
    ip = request.client.host if request.client else None
    if not u:
        audit(db, None, "login.fail", body.email[:96], ip, {"reason": st})
        raise HTTPException(423 if st == "locked" else 401, "account locked, try later" if st == "locked" else "invalid credentials")
    _cookies(response, u, db); db.commit(); audit(db, u.id, "login.ok", u.email, ip)
    return {"email": u.email, "role": u.role}


class DemoIn(BaseModel):
    code: str = Field(max_length=64)


@router.post("/auth/demo")
@limiter.limit(AUTH)
def demo(body: DemoIn, request: Request, response: Response, db: Session = Depends(get_db)):
    import os, hmac
    code = os.environ.get("DEMO_CODE", "")
    u = db.scalar(select(User).where(User.email == "demo@viewer.local"))
    if not code or not u or not hmac.compare_digest(code, body.code):
        raise HTTPException(401, "invalid access code")
    _cookies(response, u, db); db.commit()
    return {"email": u.email, "role": u.role}


@router.post("/auth/refresh")
def refresh(request: Request, response: Response, db: Session = Depends(get_db)):
    tok = request.cookies.get("refresh_token")
    r = rotate_refresh(db, tok) if tok else None
    if not r: raise HTTPException(401, "invalid refresh token")
    u, new = r; _cookies(response, u, db, refresh=new); return {"email": u.email, "role": u.role}


@router.post("/auth/logout")
def logout(response: Response):
    for c, p in (("access_token", "/"), ("refresh_token", "/api/auth"), ("csrf_token", "/")): response.delete_cookie(c, path=p)
    return {"ok": True}


@router.get("/auth/me")
def me(p: Principal = Depends(current_user)): return {"id": p.id, "email": p.email, "role": p.role}


@router.get("/health")
def health():
    ok = True
    try:
        with get_engine().connect() as c: c.execute(text("select 1"))
    except Exception: ok = False  # noqa: BLE001
    return {"status": "ok" if ok else "degraded", "db": ok, "time": time.time()}


@router.get("/doctor")
def doctor(p: Principal = Depends(require("admin"))):
    import shutil, importlib
    import httpx
    from services.copilot import llm_available
    checks = {"db_integrity": integrity_ok(), "disk_free_gb": round(shutil.disk_usage(".").free / 1e9, 1), "ollama": llm_available(), "worker_mode": get_settings().worker_mode}
    for m in ("lightgbm", "onnxruntime", "shap", "scipy"):
        try: importlib.import_module(m); checks[m] = True
        except Exception: checks[m] = False  # noqa: BLE001
    return checks


@router.get("/meta")
def meta(pk: Pack = Depends(active_pack), p: Principal = Depends(require("viewer")), db: Session = Depends(get_db)):
    from ml.benchmarks import status
    feeds = [{"feed": f.feed, "ok": f.ok, "last_fetch": f.last_fetch, "detail": f.detail} for f in db.scalars(select(FeedStatus))]
    return {**B.pack_summary(pk.id), "feeds": feeds, "packs": PK.available_packs(), "benchmarks": status()}


@router.get("/datasets/status")
def dataset_status(p: Principal = Depends(require("viewer")), db: Session = Depends(get_db)):
    from services.dataset import state
    return state(db)


@router.get("/stream")
async def stream(request: Request, p: Principal = Depends(current_user)):
    c = broker.subscribe(p.role)
    async def gen():
        seen = {}
        try:
            yield "retry: 3000\n\n"
            last_hb, last_poll = time.time(), 0.0
            while True:
                if await request.is_disconnected(): break
                try:
                    msg = await asyncio.wait_for(c.q.get(), timeout=1.0); yield sse_format(msg)
                except asyncio.TimeoutError:
                    pass
                now = time.time()
                if now - last_poll > 1.5 and broker.allowed("job.progress", p.role):  # jobs may run in an external worker process: poll
                    last_poll = now
                    from database import SessionLocal
                    s = SessionLocal()
                    try:
                        for j in s.scalars(select(Job).where(Job.updated_at >= utcnow() - timedelta(seconds=20))):
                            sig = (j.status, round(j.progress, 2), j.message)
                            if seen.get(j.id) != sig:
                                seen[j.id] = sig
                                yield sse_format({"id": 0, "type": "job.progress", "data": {"id": j.id, "kind": j.kind, "status": j.status, "progress": j.progress, "message": j.message, "error": j.error}, "ts": now})
                    finally: s.close()
                if now - last_hb > 15: last_hb = now; yield ": hb\n\n"
        finally:
            broker.unsubscribe(c)
    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


# ---------------- admin
class SwapIn(BaseModel):
    name: str = Field(pattern=r"^[a-z0-9_\-]{2,32}$"); seed: int = Field(42, ge=0, le=2147483647); size: str = Field("small", pattern="^(small|medium|large)$"); retrain: bool = True; force: bool = False; allow_warnings: bool = False


@router.get("/admin/packs")
def packs(p: Principal = Depends(require("admin")), db: Session = Depends(get_db)):
    return {"available": PK.available_packs(), "loaded": [{"id": x.id, "name": x.name, "size": x.size, "seed": x.seed, "status": x.status, "loaded_at": x.loaded_at} for x in db.scalars(select(Pack))]}


@router.post("/admin/packs/swap")
def swap(body: SwapIn, request: Request, p: Principal = Depends(require("admin")), db: Session = Depends(get_db)):
    from services.dataset import active_job
    if body.name not in {x["name"] for x in PK.available_packs()}:
        raise HTTPException(422, "Unknown dataset")
    if active_job(db):
        raise HTTPException(409, "A dataset or model job is already running")
    payload = {**body.model_dump(), "retrain": True}
    try:
        jid = J.enqueue("pack.swap", payload, p.id)
    except J.BusyDatasetJob as e:
        raise HTTPException(409, str(e)) from e
    audit(db, p.id, "pack.swap", body.name, request.client.host if request.client else None, payload)
    return {"job_id": jid}


class IngestIn(BaseModel):
    task: str = Field(pattern="^(refine|airports|overpass|boundaries|feeds)$"); args: list[str] = Field(default_factory=list, max_length=3)


@router.post("/admin/ingest")
def ingest(body: IngestIn, p: Principal = Depends(require("admin")), db: Session = Depends(get_db)):
    if body.task == "boundaries" and not (body.args and body.args[0].startswith("https://")): raise HTTPException(422, "boundaries needs an https URL")
    audit(db, p.id, "ingest", body.task, None, body.model_dump()); return {"job_id": J.enqueue("ingest", body.model_dump(), p.id)}


@router.post("/admin/models/train")
def train(allow_warnings: bool = False, p: Principal = Depends(require("admin")), db: Session = Depends(get_db)):
    from services.dataset import active_job
    if active_job(db): raise HTTPException(409, "A dataset or model job is already running")
    try:
        jid = J.enqueue("ml.train", {"allow_warnings": allow_warnings}, p.id)
    except J.BusyDatasetJob as e:
        raise HTTPException(409, str(e)) from e
    audit(db, p.id, "model.train")
    return {"job_id": jid}


@router.post("/admin/models/score")
def score(p: Principal = Depends(require("admin")), db: Session = Depends(get_db)):
    from services.dataset import active_job
    if active_job(db): raise HTTPException(409, "A dataset or model job is already running")
    try:
        return {"job_id": J.enqueue("ml.score", {}, p.id)}
    except J.BusyDatasetJob as e:
        raise HTTPException(409, str(e)) from e


@router.get("/admin/jobs")
def jobs(p: Principal = Depends(require("admin")), db: Session = Depends(get_db)):
    return [{"id": j.id, "kind": j.kind, "status": j.status, "progress": j.progress, "message": j.message, "error": j.error, "created_at": j.created_at} for j in db.scalars(select(Job).order_by(Job.id.desc()).limit(30))]


@router.get("/admin/jobs/{jid}")
def job(jid: int, p: Principal = Depends(require("admin")), db: Session = Depends(get_db)):
    j = db.get(Job, jid)
    if not j: raise HTTPException(404, "no such job")
    return {"id": j.id, "kind": j.kind, "status": j.status, "progress": j.progress, "message": j.message, "error": j.error}


@router.get("/admin/audit")
def audit_log(p: Principal = Depends(require("admin", extra=("auditor",))), db: Session = Depends(get_db), limit: int = Query(100, le=500)):
    return [{"id": a.id, "ts": a.ts, "user_id": a.user_id, "action": a.action, "target": a.target, "ip": a.ip, "detail": a.detail} for a in db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(limit))]


class UserIn(BaseModel):
    email: str = Field(max_length=160, pattern=r"^[^@\s]+@[^@\s]+$"); password: str = Field(min_length=10, max_length=200); role: str


@router.post("/admin/users")
def create_user(body: UserIn, p: Principal = Depends(require("admin")), db: Session = Depends(get_db)):
    if body.role not in ROLES: raise HTTPException(422, "bad role")
    if db.scalar(select(User).where(User.email == body.email.lower())): raise HTTPException(409, "exists")
    u = User(email=body.email.lower(), password_hash=hash_password(body.password), role=body.role); db.add(u); db.commit(); audit(db, p.id, "user.create", u.email, None, {"role": u.role})
    return {"id": u.id, "email": u.email, "role": u.role}


@router.get("/admin/users")
def users(p: Principal = Depends(require("admin")), db: Session = Depends(get_db)):
    return [{"id": u.id, "email": u.email, "role": u.role, "active": u.is_active} for u in db.scalars(select(User))]


# ---------------- dashboards (user-owned)
class DashIn(BaseModel):
    name: str = Field(max_length=96); layout: list | dict


@router.get("/dashboards")
def dashboards(p: Principal = Depends(require("viewer")), db: Session = Depends(get_db)):
    return [{"id": d.id, "name": d.name, "layout": d.layout} for d in db.scalars(select(Dashboard).where(Dashboard.user_id == p.id))]


@router.post("/dashboards")
def dash_create(body: DashIn, p: Principal = Depends(require("analyst")), db: Session = Depends(get_db)):
    d = Dashboard(user_id=p.id, name=body.name, layout=body.layout); db.add(d); db.commit(); return {"id": d.id}


@router.put("/dashboards/{did}")
def dash_update(did: int, body: DashIn, p: Principal = Depends(require("analyst")), db: Session = Depends(get_db)):
    d = db.get(Dashboard, did)
    if not d or d.user_id != p.id: raise HTTPException(404, "not found")
    d.name, d.layout = body.name, body.layout; db.commit(); return {"ok": True}


@router.delete("/dashboards/{did}")
def dash_delete(did: int, p: Principal = Depends(require("analyst")), db: Session = Depends(get_db)):
    d = db.get(Dashboard, did)
    if not d or d.user_id != p.id: raise HTTPException(404, "not found")
    db.delete(d); db.commit(); return {"ok": True}
