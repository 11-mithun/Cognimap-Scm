"""Local Windows-safe entry point; production provisioning remains explicit."""
from __future__ import annotations
import argparse
import secrets
import shutil
import subprocess
import webbrowser
from threading import Timer
from pathlib import Path


def bootstrap():
    import database
    from config import get_settings
    from models.tables import Pack, User
    from sqlalchemy import select
    from services.security import hash_password
    database.create_all()
    from services import versions
    versions.recover()
    if get_settings().is_prod:
        return
    with database.session_scope() as db:
        for role in ('admin', 'planner', 'analyst', 'viewer'):
            email = f'{role}@local.test'
            if not db.scalar(select(User.id).where(User.email == email)):
                password = secrets.token_urlsafe(18)
                db.add(User(email=email, password_hash=hash_password(password), role=role))
                print(f'New local login: {email} / {password}', flush=True)
        empty = not db.scalar(select(Pack.id).where(Pack.status == 'active'))
    if empty:
        from simulator.generate import generate
        from simulator.loader import load_pack
        print('Loading small synthetic demo pack...', flush=True)
        load_pack(generate('daimler', 42, 'small'))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8000)
    parser.add_argument('--reload', action='store_true')
    parser.add_argument('--open', action='store_true')
    parser.add_argument('--with-web', action='store_true')
    a = parser.parse_args(argv)
    bootstrap()
    root = Path(__file__).resolve().parent.parent
    web = None
    try:
        if a.with_web:
            npm = shutil.which('npm.cmd') or shutil.which('npm')
            if not npm:
                raise SystemExit('Install Node.js first, or omit --with-web.')
            if not (root / 'frontend/node_modules/next').exists():
                raise SystemExit('Run npm ci in frontend first.')
            import os
            web = subprocess.Popen([npm, 'run', 'dev'], cwd=root / 'frontend', env={**os.environ, 'NEXT_PUBLIC_API_URL': f'http://localhost:{a.port}'})
        print(f'API: http://localhost:{a.port}/api/docs | Web: http://localhost:3000', flush=True)
        if a.open:
            timer = Timer(2, webbrowser.open, args=['http://localhost:3000' if a.with_web else f'http://localhost:{a.port}/api/docs']); timer.daemon = True; timer.start()
        import uvicorn
        uvicorn.run('asgi:app', host='127.0.0.1', port=a.port, reload=a.reload)
    finally:
        if web:
            web.terminate()
