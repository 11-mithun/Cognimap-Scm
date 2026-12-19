from __future__ import annotations
from fastapi import Cookie, Depends, Header, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session
from database import get_db
from models.tables import Pack, User
from services.security import RANK, decode


class Principal:
    def __init__(self, id, role, email=None, device=False):
        self.id, self.role, self.email, self.device = id, role, email, device


def current_user(request: Request, db: Session = Depends(get_db)) -> Principal:
    tok = request.cookies.get("access_token")
    d = decode(tok, "access") if tok else None
    if not d:
        raise HTTPException(401, "not authenticated")
    u = db.get(User, int(d["sub"]))
    if not u or not u.is_active:
        raise HTTPException(401, "inactive user")
    return Principal(u.id, u.role, u.email)


def csrf_guard(request: Request):
    if request.method in ("POST", "PUT", "PATCH", "DELETE") and request.cookies.get("access_token"):
        c, h = request.cookies.get("csrf_token"), request.headers.get("x-csrf-token")
        if not c or not h or c != h:
            raise HTTPException(403, "CSRF token missing or invalid")


def require(min_role: str = "viewer", *, extra: tuple[str, ...] = ()):
    """min_role by rank (auditor == viewer rank); `extra` roles always allowed (e.g. auditor for audit routes)."""
    def dep(request: Request, p: Principal = Depends(current_user)) -> Principal:
        if p.role in extra:
            pass
        elif RANK.get(p.role, 0) < RANK[min_role]:
            raise HTTPException(403, f"requires role {min_role}")
        csrf_guard(request)
        return p
    return dep


def writer(p: Principal = Depends(require("planner"))):
    return p


def active_pack(request: Request, db: Session = Depends(get_db)) -> Pack:
    from services.dataset import active_job, revision
    if active_job(db):
        raise HTTPException(409, "Dataset change or model training in progress")
    pk = db.scalar(select(Pack).where(Pack.status == "active").order_by(Pack.id.desc()))
    if not pk:
        raise HTTPException(409, "no active pack loaded; ask an admin to generate/load one")
    expected = request.headers.get("X-Pack-Revision")
    if expected and expected != revision(pk):
        raise HTTPException(409, "Dataset changed; refresh your workspace")
    return pk


def device_or_planner(request: Request, x_device_token: str | None = Header(default=None), db: Session = Depends(get_db)) -> Principal:
    if x_device_token:
        d = decode(x_device_token, "device")
        if not d:
            raise HTTPException(401, "bad device token")
        return Principal(d["sub"], "device", device=True)
    return require("planner")(request, current_user(request, db))
