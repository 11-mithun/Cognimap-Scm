from __future__ import annotations
import logging
from contextlib import contextmanager
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker, Session
from config import get_settings

log = logging.getLogger("db")


class Base(DeclarativeBase):
    pass


_engine = None
_Session = None


def _pragmas(dbapi_con, _):
    cur = dbapi_con.cursor()
    cur.execute("PRAGMA journal_mode=WAL")
    cur.execute("PRAGMA synchronous=NORMAL")
    cur.execute("PRAGMA cache_size=10000")
    cur.execute("PRAGMA temp_store=MEMORY")
    cur.execute("PRAGMA foreign_keys=ON")
    cur.execute("PRAGMA busy_timeout=5000")
    cur.close()


def init_engine(url: str | None = None):
    global _engine, _Session
    url = url or get_settings().database_url
    if _engine is not None:
        _engine.dispose()
    kw = {"connect_args": {"check_same_thread": False}} if url.startswith("sqlite") else {}
    if ":memory:" in url:
        from sqlalchemy.pool import StaticPool
        kw["poolclass"] = StaticPool
    _engine = create_engine(url, future=True, **kw)
    if url.startswith("sqlite"):
        event.listen(_engine, "connect", _pragmas)
    _Session = sessionmaker(_engine, expire_on_commit=False, future=True)
    return _engine


def get_engine():
    return _engine or init_engine()


def SessionLocal() -> Session:
    get_engine()
    return _Session()


@contextmanager
def session_scope():
    s = SessionLocal()
    try:
        yield s
        s.commit()
    except Exception:
        s.rollback()
        raise
    finally:
        s.close()


def get_db():
    s = SessionLocal()
    try:
        yield s
    finally:
        s.close()


def create_all():
    import models.tables  # noqa: F401  (register tables)
    Base.metadata.create_all(get_engine())
    with get_engine().begin() as c:
        c.execute(text("CREATE INDEX IF NOT EXISTS ix_v3_orders_pack_supplier_received ON orders(pack_id,supplier_id,received_at)"))
        c.execute(text("CREATE INDEX IF NOT EXISTS ix_v3_links_pack_source ON supplier_links(pack_id,from_supplier_id)"))
        c.execute(text("CREATE INDEX IF NOT EXISTS ix_v3_risk_pack_entity ON risk_scores(pack_id,entity_type,entity_id,risk_type)"))
        c.execute(text("CREATE INDEX IF NOT EXISTS ix_v3_work_pack_user ON work_items(pack_id,user_id,id)"))
        c.execute(text("CREATE VIRTUAL TABLE IF NOT EXISTS infra_rtree USING rtree(id, minx, maxx, miny, maxy)"))


def integrity_ok() -> bool:
    with get_engine().connect() as c:
        return c.execute(text("PRAGMA integrity_check")).scalar() == "ok"
