"""Single active dataset lifecycle. All authenticated workspaces share the same revision."""
from sqlalchemy import select
from models.tables import Job, Pack

KINDS = ("pack.swap", "pack.load", "ml.train", "ml.score")


def active_job(db):
    return db.scalar(select(Job).where(Job.kind.in_(KINDS), Job.status.in_(("queued", "running"))).order_by(Job.id).limit(1))


def revision(pack):
    return f"{pack.id}:{pack.loaded_at.isoformat()}" if pack else None


def state(db):
    from workers.jobs import LIVE
    from services.packs import available_packs
    pk = db.scalar(select(Pack).where(Pack.status == "active").order_by(Pack.id.desc()))
    job = active_job(db) or db.scalar(select(Job).where(Job.kind.in_(KINDS)).order_by(Job.id.desc()).limit(1))
    j = None
    if job:
        j = {"id": job.id, "kind": job.kind, "status": job.status, "progress": job.progress, "message": job.message, "error": job.error}
        if job.status == "running":
            j.update(LIVE.get(job.id, {}))
    return {"revision": revision(pk), "pack": {"name": pk.name, "display_name": pk.display_name, "size": pk.size, "seed": pk.seed} if pk else None,
            "available": available_packs(), "saved_versions": __import__("services.versions", fromlist=["available"]).available(), "job": j, "busy": bool(j and j["status"] in ("queued", "running"))}


def backup_before_switch(job_id):
    """Consistent SQLite online backup, including committed WAL data. Never export it to the web."""
    import sqlite3
    from pathlib import Path
    from config import get_settings
    from database import get_engine
    from datetime import datetime, timezone
    engine = get_engine()
    if engine.dialect.name != "sqlite" or not engine.url.database or engine.url.database == ":memory:":
        return None
    directory = Path(get_settings().data_dir) / "dataset-backups"
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
    target = directory / f"before-switch-{timestamp}-{job_id}.sqlite3"
    source = engine.raw_connection()
    dest = None
    try:
        dest = sqlite3.connect(target)
        source.driver_connection.backup(dest)
        if dest.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise RuntimeError("Dataset backup failed integrity check")
    except Exception:
        if dest is not None: dest.close(); dest = None
        target.unlink(missing_ok=True)
        raise
    finally:
        if dest is not None: dest.close()
        source.close()
    try: target.chmod(0o600)
    except OSError: pass
    return target
