"""Job queue (SQLite table) + embedded worker thread. Handlers are registered by kind; progress is polled by SSE."""
from __future__ import annotations
import logging, threading, time, traceback
from typing import Callable
from sqlalchemy import select, text, update
from database import session_scope
from models.tables import Job, utcnow

log = logging.getLogger("jobs")
HANDLERS: dict[str, Callable] = {}


def handler(kind):
    def deco(fn):
        HANDLERS[kind] = fn
        return fn
    return deco


class BusyDatasetJob(Exception):
    pass


def enqueue(kind: str, payload: dict | None = None, user_id: int | None = None) -> int:
    with session_scope() as s:
        from services.dataset import KINDS, active_job
        if kind in KINDS:
            # Serialize competing lifecycle submissions even across two browser tabs.
            if s.bind.dialect.name == "sqlite":
                s.execute(text("BEGIN IMMEDIATE"))
            if active_job(s):
                raise BusyDatasetJob("A dataset or model job is already running")
        j = Job(kind=kind, payload=payload or {}, created_by=user_id)
        s.add(j); s.flush()
        return j.id


LIVE: dict[int, dict] = {}


def set_progress(job_id: int, p: float, msg: str = "", persist: bool = True):
    """persist=False is used while a bulk-load transaction holds the SQLite writer lock (progress goes to memory + SSE only)."""
    LIVE[job_id] = {"progress": float(min(max(p, 0), 1)), "message": msg[:200]}
    if not persist:
        from services.events import broker
        broker.publish("job.progress", {"id": job_id, "status": "running", **LIVE[job_id]})
        return
    with session_scope() as s:
        j = s.get(Job, job_id)
        j.progress, j.message, j.updated_at = float(min(max(p, 0), 1)), msg[:200], utcnow()


def run_one(job_id: int) -> str:
    with session_scope() as s:
        j = s.get(Job, job_id)
        kind, payload = j.kind, dict(j.payload or {})
        j.status, j.updated_at = "running", utcnow()
    try:
        fn = HANDLERS[kind]
        fn(job_id, payload)
        with session_scope() as s:
            j = s.get(Job, job_id); j.status, j.progress, j.updated_at = "done", 1.0, utcnow()
        LIVE.pop(job_id, None)
        return "done"
    except Exception as e:  # noqa: BLE001
        log.error("job %s failed: %s", job_id, traceback.format_exc())
        with session_scope() as s:
            j = s.get(Job, job_id); j.status, j.error, j.updated_at = "failed", f"{type(e).__name__}: {e}"[:2000], utcnow()
        LIVE.pop(job_id, None)
        return "failed"


class Worker(threading.Thread):
    """Single-writer worker: one job at a time (SQLite single-writer friendly, laptop-friendly)."""
    def __init__(self, poll=1.0):
        super().__init__(daemon=True, name="job-worker")
        self.poll, self.stop_evt = poll, threading.Event()

    def run(self):
        from services import versions
        try:
            versions.recover()
        except Exception:
            log.exception("Dataset recovery failed; worker stopped to protect data")
            return
        # A previous interrupted embedded run must not leave the UI blocked forever.
        with session_scope() as s:
            s.execute(update(Job).where(Job.status == "running").values(status="failed",error="Worker stopped before completion; inspect the active dataset and retry.",updated_at=utcnow()))
        while not self.stop_evt.is_set():
            try:
                with session_scope() as s:
                    jid = s.scalar(select(Job.id).where(Job.status == "queued").order_by(Job.id).limit(1))
                if jid:
                    run_one(jid)
                    continue
            except Exception:  # noqa: BLE001
                log.exception("worker loop")
            self.stop_evt.wait(self.poll)

    def stop(self):
        self.stop_evt.set()


def drain(max_jobs=50):
    """Run queued jobs synchronously (tests / CLI)."""
    n = 0
    while n < max_jobs:
        with session_scope() as s:
            jid = s.scalar(select(Job.id).where(Job.status == "queued").order_by(Job.id).limit(1))
        if not jid:
            break
        run_one(jid); n += 1
    return n
