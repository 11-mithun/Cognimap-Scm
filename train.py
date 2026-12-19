"""Generate, train, score and export a synthetic pack in one command."""
import argparse
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'backend'))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--company', default='daimler')
    p.add_argument('--size', choices=['small', 'medium', 'large'], default='large')
    p.add_argument('--seed', type=int, default=42)
    p.add_argument('--fast', action='store_true', help='Use small pack; quality gates still apply')
    p.add_argument('--refresh-feeds', action='store_true')
    p.add_argument('--force', action='store_true')
    p.add_argument('--strict', action='store_true', help='Restore previous workspace if any model gate fails')
    a = p.parse_args(argv)
    from database import create_all, session_scope
    from models.tables import Pack, ModelRegistry
    from sqlalchemy import select
    from simulator.generate import generate
    from simulator.loader import load_pack
    from ml.train import train_all, MODELS, data_hash
    from ml.scoring import score_pack
    from config import get_settings
    create_all()
    from services import versions
    versions.recover()
    versions.begin()
    try:
        status = _run(a, create_all, session_scope, Pack, ModelRegistry, select, generate, load_pack, train_all, MODELS, data_hash, score_pack, get_settings)
        if status and a.strict:
            versions.recover()
            print("Quality gates failed; previous workspace restored.")
        else:
            versions.finish()
        return status
    except BaseException:
        versions.recover()
        raise


def _run(a, create_all, session_scope, Pack, ModelRegistry, select, generate, load_pack, train_all, MODELS, data_hash, score_pack, get_settings):
    size = 'small' if a.fast else a.size
    with session_scope() as db:
        pack = db.scalar(select(Pack).where(Pack.status == 'active'))
    if a.force or not pack or (pack.name, pack.seed, pack.size) != (a.company, a.seed, size):
        print('1/5 Generate and load pack', flush=True)
        pid = load_pack(generate(a.company, a.seed, size))
    else:
        pid = pack.id
        print('1/5 Reusing matching active pack', flush=True)
    if a.refresh_feeds:
        from ingest.feeds import run_all
        run_all(pid)
    dh = data_hash(pid)
    with session_scope() as db:
        existing = {m.name: m.metrics for m in db.scalars(select(ModelRegistry).where(ModelRegistry.pack_id == pid, ModelRegistry.status == 'active', ModelRegistry.data_hash == dh)) if (m.metrics or {}).get('gate', {}).get('passed') and m.path and Path(m.path, 'model.joblib').is_file()}
    if a.force:
        existing = {}
    pending = [n for n in MODELS if n not in existing]
    print('2/5 Train:', ', '.join(pending) or 'all passed models reused', flush=True)
    results = {**existing, **(train_all(pid, pending, progress=lambda f, msg: print(f'{f:.0%} {msg}', flush=True)) if pending else {})}
    if any(m.get('error') for m in results.values()):
        raise RuntimeError('Model training failed; previous workspace will be restored')
    if a.strict and any(not results.get(n, {}).get('gate', {}).get('passed') for n in MODELS):
        return 1
    print('3/5 Score network', flush=True)
    score_pack(pid)
    print('4/5 Export snapshot', flush=True)
    import json
    from export.snapshot import build
    dest = ROOT / 'frontend/public/demo-snapshot.json'
    tmp = dest.with_suffix('.tmp'); tmp.write_text(json.dumps(build(pid), separators=(',', ':')), encoding='utf-8'); tmp.replace(dest)
    print('5/5 Model cards', flush=True)
    import subprocess
    subprocess.run([sys.executable, str(ROOT / 'tools/model_cards.py'), get_settings().database_url], cwd=ROOT, check=True)
    print(f'{"Model":24} Quality')
    for name, m in results.items():
        print(f'{name:24} {"PASS — beats required baseline" if m.get("gate", {}).get("passed") else "FAIL — " + str(m.get("error") or m.get("skipped") or m.get("gate", {}).get("rule", "no gate"))}')
    return int(any(not results.get(n, {}).get('gate', {}).get('passed') for n in MODELS))


if __name__ == '__main__':
    raise SystemExit(main())
