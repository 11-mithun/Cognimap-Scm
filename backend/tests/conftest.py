import os, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("APP_ENV", "test")
os.environ["RATE_ENABLED"] = "false"
import pytest


@pytest.fixture(scope="session")
def small_pack(tmp_path_factory):
    from simulator.generate import generate
    root = tmp_path_factory.mktemp("packs")
    return {c: generate(c, 11, "small", str(root)) for c in ("daimler", "hitachi")}


@pytest.fixture()
def db(tmp_path):
    import database
    database.init_engine(f"sqlite:///{tmp_path/'t.db'}")
    database.create_all()
    return database
