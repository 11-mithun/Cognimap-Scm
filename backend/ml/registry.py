from __future__ import annotations
import json, time
from functools import lru_cache
from pathlib import Path
import joblib
from sqlalchemy import select, update
from config import get_settings
from database import session_scope
from models.tables import ModelRegistry, Pack


def art_dir(pack_name: str, model: str, version: str) -> Path:
    d = Path(get_settings().artifacts_dir) / pack_name / model / version
    d.mkdir(parents=True, exist_ok=True)
    return d


def register_many(pack_id: int, entries: list[dict]):
    """Deploy a complete batch in one SQLite transaction, never half a model set."""
    with session_scope() as s:
        for entry in entries:
            s.execute(update(ModelRegistry).where(ModelRegistry.pack_id == pack_id, ModelRegistry.name == entry["name"]).values(status="archived"))
            s.add(ModelRegistry(pack_id=pack_id, status="active", **entry))


def register(pack_id: int, name: str, version: str, metrics: dict, data_hash: str, path: str):
    register_many(pack_id, [dict(name=name,version=version,metrics=metrics,data_hash=data_hash,path=path)])


@lru_cache(maxsize=64)
def _load(path: str, mtime: float):
    return joblib.load(Path(path) / "model.joblib")


def load(pack_id: int, name: str):
    """Returns (artifact dict, version, metrics) for the active model or None."""
    with session_scope() as s:
        r = s.scalar(select(ModelRegistry).where(ModelRegistry.pack_id == pack_id, ModelRegistry.name == name, ModelRegistry.status == "active").order_by(ModelRegistry.id.desc()))
        if not r or not r.path or not (Path(r.path) / "model.joblib").exists():
            return None
        return _load(r.path, (Path(r.path) / "model.joblib").stat().st_mtime), r.version, r.metrics


def onnx_session(pack_id: int, name: str, key: str):
    import onnxruntime as ort
    with session_scope() as s:
        r = s.scalar(select(ModelRegistry).where(ModelRegistry.pack_id == pack_id, ModelRegistry.name == name, ModelRegistry.status == "active"))
        f = Path(r.path) / f"{key}.onnx" if r and r.path else None
    if f and f.exists():
        so = ort.SessionOptions(); so.intra_op_num_threads = 1
        return ort.InferenceSession(str(f), so, providers=["CPUExecutionProvider"])
    return None


def pack_name(pack_id: int) -> str:
    with session_scope() as s:
        return s.get(Pack, pack_id).name
