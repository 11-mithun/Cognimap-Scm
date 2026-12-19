from __future__ import annotations
import secrets, uuid
from datetime import datetime, timedelta, timezone
import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, InvalidHashError
from sqlalchemy import select
from sqlalchemy.orm import Session
from config import get_settings
from models.tables import AuditLog, RefreshToken, User, utcnow

ph = PasswordHasher()  # Argon2id by default
ROLES = ("admin", "planner", "analyst", "viewer", "auditor")
RANK = {"viewer": 1, "auditor": 1, "analyst": 2, "planner": 3, "admin": 4}
ALGO = "HS256"


def hash_password(pw: str) -> str:
    return ph.hash(pw)


def verify_password(h: str, pw: str) -> bool:
    try:
        return ph.verify(h, pw)
    except (VerifyMismatchError, InvalidHashError):
        return False


def _now():
    return datetime.now(timezone.utc)


def make_access(user: User) -> str:
    s = get_settings()
    return jwt.encode({"sub": str(user.id), "role": user.role, "typ": "access", "exp": _now() + timedelta(minutes=s.access_ttl_min), "iat": _now()}, s.jwt_secret, ALGO)


def make_device_token(device_id: str, days: int = 30) -> str:
    s = get_settings()
    return jwt.encode({"sub": device_id, "role": "device", "typ": "device", "exp": _now() + timedelta(days=days)}, s.jwt_secret, ALGO)


def decode(token: str, typ: str) -> dict | None:
    try:
        d = jwt.decode(token, get_settings().jwt_secret, algorithms=[ALGO])
        return d if d.get("typ") == typ else None
    except jwt.PyJWTError:
        return None


def issue_refresh(db: Session, user: User, family: str | None = None) -> str:
    s = get_settings()
    jti, fam = uuid.uuid4().hex, family or uuid.uuid4().hex
    exp = _now() + timedelta(days=s.refresh_ttl_days)
    db.add(RefreshToken(user_id=user.id, jti=jti, family=fam, expires_at=exp.replace(tzinfo=None)))
    db.flush()
    return jwt.encode({"sub": str(user.id), "jti": jti, "fam": fam, "typ": "refresh", "exp": exp}, s.jwt_secret, ALGO)


def rotate_refresh(db: Session, token: str) -> tuple[User, str] | None:
    """Rotation with reuse detection: a replayed (revoked) token revokes the whole family."""
    d = decode(token, "refresh")
    if not d:
        return None
    rt = db.scalar(select(RefreshToken).where(RefreshToken.jti == d["jti"]))
    if rt is None:
        return None
    if rt.revoked:
        for t in db.scalars(select(RefreshToken).where(RefreshToken.family == rt.family)):
            t.revoked = True
        db.commit()
        return None
    if rt.expires_at < utcnow():
        return None
    user = db.get(User, rt.user_id)
    if not user or not user.is_active:
        return None
    rt.revoked = True
    new = issue_refresh(db, user, rt.family)
    db.commit()
    return user, new


def authenticate(db: Session, email: str, password: str) -> tuple[User | None, str]:
    s = get_settings()
    u = db.scalar(select(User).where(User.email == email.lower().strip()))
    if not u or not u.is_active:
        ph.hash("dummy-timing-equaliser")
        return None, "invalid"
    if u.locked_until and u.locked_until > utcnow():
        return None, "locked"
    if verify_password(u.password_hash, password):
        u.failed_attempts, u.locked_until = 0, None
        db.commit()
        return u, "ok"
    u.failed_attempts += 1
    if u.failed_attempts >= s.lockout_attempts:
        u.locked_until = utcnow() + timedelta(minutes=s.lockout_minutes)
        u.failed_attempts = 0
    db.commit()
    return None, "invalid"


def audit(db: Session, user_id: int | None, action: str, target: str | None = None, ip: str | None = None, detail: dict | None = None):
    db.add(AuditLog(user_id=user_id, action=action, target=target, ip=ip, detail=detail))
    db.commit()


def new_csrf() -> str:
    return secrets.token_urlsafe(24)
