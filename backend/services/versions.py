"""Local version vault. Only the active pack lives in the operational DB; archive/restore
pack-owned tables transactionally, leaving authentication, jobs and audit history intact.
Archive files are private SQLite backups, never accepted from HTTP uploads.
"""
from pathlib import Path
import os
import sqlite3
import json
from sqlalchemy import select
from database import Base, get_engine, session_scope
from models.tables import Pack, utcnow


def directory():
    db = get_engine().url.database
    if not db or db == ':memory:':
        raise RuntimeError('Version vault requires a file-backed SQLite database')
    p = Path(db).resolve().parent / (Path(db).name + '.versions')
    p.mkdir(mode=0o700, parents=True, exist_ok=True)
    return p


def key(name, size, seed):
    if not name or not name.replace('-', '').replace('_', '').isalnum() or size not in ('small', 'medium', 'large'):
        raise ValueError('Invalid dataset version')
    return f'{name}-{size}-{int(seed)}.sqlite3'


def current():
    with session_scope() as s:
        p = s.scalar(select(Pack).where(Pack.status == 'active'))
        return (p.name, p.size, p.seed) if p else None


def archive(path):
    temp = path.with_suffix('.tmp')
    temp.unlink(missing_ok=True)
    src = get_engine().raw_connection()
    try:
        dst = sqlite3.connect(temp)
        try:
            src.driver_connection.backup(dst)
            if dst.execute('PRAGMA quick_check').fetchone()[0] != 'ok':
                raise RuntimeError('Archive integrity check failed')
        finally:
            dst.close()
        os.replace(temp, path)
        try:
            path.chmod(0o600)
        except OSError:
            pass
    finally:
        src.close()
        temp.unlink(missing_ok=True)


def available():
    try:
        return sorted(p.stem for p in directory().glob('*.sqlite3') if not p.name.startswith('_'))
    except (OSError, RuntimeError):
        return []


def restore(path):
    """Restore domain data and model registry together. Preserve accounts and job history.
    Route cache is restored too because shipments may reference route IDs.
    """
    if not path.is_file():
        raise RuntimeError("Saved dataset archive is missing")
    tables = [t.name for t in Base.metadata.sorted_tables if 'pack_id' in t.c or t.name in ('packs', 'vehicle_positions', 'notifications', 'carbon_factors')]
    raw = get_engine().raw_connection()
    c = raw.driver_connection
    attached = False
    try:
        c.execute('ATTACH DATABASE ? AS saved', (str(path),))
        attached = True
        c.execute('BEGIN IMMEDIATE')
        c.execute('PRAGMA defer_foreign_keys=ON')
        for t in reversed(tables):
            c.execute(f'DELETE FROM main."{t}"')
        for t in tables:
            old = {r[1] for r in c.execute(f'PRAGMA saved.table_info("{t}")')}
            cols = [r[1] for r in c.execute(f'PRAGMA main.table_info("{t}")') if r[1] in old]
            if not cols:
                continue
            fields = ','.join(f'"{col}"' for col in cols)
            where = ' WHERE user_id IN (SELECT id FROM main.users)' if t == 'notifications' else ''
            c.execute(f'INSERT INTO main."{t}" ({fields}) SELECT {fields} FROM saved."{t}"{where}')
        # Force a fresh client revision even when restored IDs match the previous pack.
        c.execute('UPDATE packs SET loaded_at=? WHERE status=\'active\'', (utcnow().isoformat(sep=' '),))
        if c.execute('PRAGMA foreign_key_check').fetchone():
            raise RuntimeError('Archive restore would violate foreign keys')
        c.commit()
    except Exception:
        c.rollback()
        raise
    finally:
        try:
            if attached:
                c.execute('DETACH DATABASE saved')
        finally:
            raw.close()
    from ml.registry import _load
    _load.cache_clear()


def begin():
    root = directory()
    rollback = root / '_rollback.sqlite3'
    archive(rollback)
    old = current()
    if old:
        archive(root / key(*old))
    marker = root / '_pending.json'
    tmp = marker.with_suffix('.tmp')
    tmp.write_text(json.dumps({'rollback': rollback.name}))
    os.replace(tmp, marker)
    return rollback


def finish():
    root = directory()
    (root / '_pending.json').unlink(missing_ok=True)
    (root / '_rollback.sqlite3').unlink(missing_ok=True)


def recover():
    root = directory()
    if (root / '_pending.json').exists():
        restore(root / '_rollback.sqlite3')
        finish()
        return True
    return False
