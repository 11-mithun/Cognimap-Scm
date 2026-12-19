from __future__ import annotations
import logging, os, uuid
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from slowapi.util import get_remote_address
from config import get_settings
import database
from routers import core, domain, network, work, imports, twin

log = logging.getLogger("app")
CSP = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'"


def create_app(start_background: bool | None = None) -> FastAPI:
    s = get_settings()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s rid=%(rid)s %(message)s" if False else "%(asctime)s %(levelname)s %(name)s %(message)s")
    database.create_all()
    from ratelimit import limiter

    @asynccontextmanager
    async def lifespan(app):
        bg = start_background if start_background is not None else s.app_env != "test"
        worker = sched = None
        if bg:
            from workers.jobs import Worker
            from apscheduler.schedulers.background import BackgroundScheduler
            if s.worker_mode == "embedded":
                worker = Worker(); worker.start()
            sched = BackgroundScheduler(daemon=True)
            from services.live import tick
            sched.add_job(tick, "interval", seconds=10 if s.low_power_mode else 5, max_instances=1, coalesce=True)
            def feeds():
                from ingest.feeds import run_all
                from services.packs import active_pack_id
                from services.dataset import active_job
                with database.session_scope() as db:
                    if active_job(db): return
                pid = active_pack_id()
                if pid: run_all(pid)
            if not s.low_power_mode: sched.add_job(feeds, "interval", minutes=s.feed_interval_minutes, max_instances=1, coalesce=True)
            sched.start()
        yield
        if worker: worker.stop()
        if sched: sched.shutdown(wait=False)

    app = FastAPI(title="CogniMap-SCM API", version="3.0.0", lifespan=lifespan, docs_url="/api/docs" if not s.is_prod else None, openapi_url="/api/openapi.json" if not s.is_prod else None)
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    app.add_middleware(SlowAPIMiddleware)
    app.add_middleware(CORSMiddleware, allow_origins=s.cors_list, allow_credentials=True, expose_headers=["X-Request-ID"], allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"], allow_headers=["Content-Type", "X-CSRF-Token", "X-Device-Token", "X-Pack-Revision"])

    @app.middleware("http")
    async def secure(request: Request, call_next):
        rid = request.headers.get("x-request-id", uuid.uuid4().hex[:12])
        try:
            resp = await call_next(request)
        except Exception:  # noqa: BLE001
            log.exception("unhandled rid=%s", rid)
            resp = JSONResponse({"detail": "internal error", "request_id": rid}, status_code=500)
        resp.headers.update({"X-Request-ID": rid, "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer", "Content-Security-Policy": CSP,
                             "Permissions-Policy": "geolocation=(self), camera=(), microphone=()", "X-Robots-Tag": "noindex, nofollow", "Cache-Control": resp.headers.get("Cache-Control", "no-store")})
        if s.is_prod: resp.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return resp

    for r in (core.router, network.router, domain.router, work.router, imports.router, twin.router): app.include_router(r)
    import services.packs  # noqa: F401  (register job handlers)
    return app


app = None


def get_app():
    global app
    if app is None: app = create_app()
    return app

if __name__ == "__main__":
    from launch import main
    main()
