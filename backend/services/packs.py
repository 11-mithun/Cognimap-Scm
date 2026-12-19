"""Pack lifecycle: generate / load / swap (transactional, with rollback) + job handlers."""
from __future__ import annotations
import json
from pathlib import Path
from sqlalchemy import select
from config import get_settings
from database import session_scope, create_all
from models.tables import Pack
from services.events import broker
from workers.jobs import handler, set_progress, enqueue


def pack_dir(name: str) -> Path:
    if not name.replace("_", "").replace("-", "").isalnum():
        raise ValueError("invalid pack name")
    return Path(get_settings().packs_dir) / name


def available_packs() -> list[dict]:
    from simulator.generate import HERE
    base = Path(get_settings().packs_dir)
    out = []
    for f in sorted((HERE / "companies").glob("[a-z]*.yaml")):
        n = f.stem
        out.append({"name": n, "generated": (base / n / "manifest.json").exists()})
    return out


@handler("pack.generate")
def h_generate(job_id, p):
    from simulator.generate import generate
    set_progress(job_id, .05, f"generating {p['name']} ({p.get('size', 'small')})")
    generate(p["name"], int(p.get("seed", 42)), p.get("size", "small"))
    set_progress(job_id, 1.0, "generated")


def ensure_pack(p, job_id):
    """Do not silently reuse a different size/seed; validate the actual files before loading."""
    from simulator.generate import generate
    from simulator.validate import validate_pack
    name, seed, size = p["name"], int(p.get("seed", 42)), p.get("size", "small")
    if name not in {x["name"] for x in available_packs()}:
        raise ValueError("unknown company pack")
    d = pack_dir(name)
    try:
        m = json.loads((d / "manifest.json").read_text())
    except (OSError, ValueError):
        m = {}
    if (m.get("company"), m.get("seed"), m.get("size")) != (name, seed, size):
        set_progress(job_id, .03, f"Generating {name} / {size} / seed {seed}")
        d = generate(name, seed, size)
    errs = validate_pack(d)
    if errs:
        raise ValueError("; ".join(errs[:5]))
    return d


def train_and_score(job_id, pid, start=.0):
    from ml.train import train_all
    from ml.scoring import score_pack
    results = train_all(pid, progress=lambda x, m: set_progress(job_id, start + (.94-start)*x, m))
    set_progress(job_id, .95, "Scoring the active dataset")
    score_pack(pid)
    broker.publish("risk.updated", {"pack_id": pid})
    errors = [n for n, m in results.items() if m.get("error")]
    gates = [n for n, m in results.items() if not m.get("gate", {}).get("passed")]
    if errors:
        raise RuntimeError("Dataset loaded; training errors: " + ", ".join(errors) + ". Retrain from the dataset switcher.")
    return "Ready; quality checks need review: " + ", ".join(gates) if gates else "Ready; models trained and scored"


@handler("pack.load")
def h_load(job_id, p):
    from simulator.loader import load_pack
    from services import versions
    requested = (p["name"], p.get("size", "small"), int(p.get("seed", 42)))
    if requested[0] not in {x["name"] for x in available_packs()}:
        raise ValueError("Unknown company pack")
    target = versions.directory() / versions.key(*requested)
    d = None if target.exists() and not p.get("force") else ensure_pack(p, job_id)
    set_progress(job_id, .08, "Saving current dataset version")
    versions.begin()
    try:
        if d is None:
            versions.restore(target)
            pid = active_pack_id()
            message = "Restored saved dataset and model registry"
        else:
            pid = load_pack(d, progress=lambda x, m: set_progress(job_id, .1 + .55 * x, m, persist=False))
            message = train_and_score(job_id, pid, .68) if p.get("retrain", True) else "Dataset loaded; models not retrained"
            if "need review" in message and not p.get("allow_warnings", False):
                raise RuntimeError(message + "; previous dataset restored. Review gates or explicitly allow warnings.")
        versions.finish()
        set_progress(job_id, 1.0, message)
    except Exception:
        versions.recover()
        raise
    finally:
        broker.publish("pack.changed", {"pack": (versions.current() or (None,))[0], "pack_id": active_pack_id()})


@handler("pack.swap")
def h_swap(job_id, p):
    h_load(job_id, p)


@handler("ml.train")
def h_train(job_id, p):
    from services import versions
    pid = p.get("pack_id") or active_pack_id()
    if not pid:
        raise ValueError("No active dataset")
    versions.begin()
    try:
        message = train_and_score(job_id, pid)
        if "need review" in message and not p.get("allow_warnings", False):
            raise RuntimeError(message + "; previous model set restored")
        versions.finish()
        set_progress(job_id, 1.0, message)
    except Exception:
        versions.recover()
        raise


@handler("ml.score")
def h_score(job_id, p):
    from ml.scoring import score_pack
    score_pack(p.get("pack_id") or active_pack_id())
    broker.publish("risk.updated", {})


def active_pack_id() -> int | None:
    with session_scope() as s:
        return s.scalar(select(Pack.id).where(Pack.status == "active").order_by(Pack.id.desc()))


@handler("ingest")
def h_ingest(job_id, p):
    from ingest.run import run
    set_progress(job_id, .1, f"ingest {p['task']}")
    res = run(p["task"], *[str(a) for a in p.get("args", [])])
    set_progress(job_id, 1.0, json.dumps(res)[:180])
    broker.publish("risk.updated", {"ingest": p["task"]})
