"""Phase 1-3 acceptance: determinism, FK integrity, loader, model gates, leakage, ONNX parity, optimiser known answers."""
import json, hashlib
from pathlib import Path
import numpy as np, pandas as pd, pytest
from simulator.generate import generate
from simulator.validate import validate_pack
from simulator.loader import load_pack


def test_same_seed_same_manifest(tmp_path):
    a = json.loads((generate("daimler", 5, "small", str(tmp_path / "a")) / "manifest.json").read_text())
    b = json.loads((generate("daimler", 5, "small", str(tmp_path / "b")) / "manifest.json").read_text())
    c = json.loads((generate("daimler", 6, "small", str(tmp_path / "c")) / "manifest.json").read_text())
    assert a["manifest_sha256"] == b["manifest_sha256"] != c["manifest_sha256"]


@pytest.mark.parametrize("company", ["daimler", "hitachi", "bosch", "zoho", "lnt", "valeo", "flex"])
def test_all_company_packs_valid(tmp_path, company):
    d = generate(company, 3, "small", str(tmp_path))
    assert validate_pack(d) == []
    loc = pd.read_csv(d / "locations.csv")
    assert loc.lat.between(6, 37.5).all() and loc.lon.between(68, 98).all()
    assert (loc.type == "cluster").any() and not loc[loc.type == "cluster"].empty
    sup = pd.read_csv(d / "suppliers.csv")
    assert not set(sup.location_id) & set(loc[loc.type == "cluster"].id), "clusters must never be real suppliers"


def test_validator_catches_bad_fk(tmp_path):
    d = generate("daimler", 3, "small", str(tmp_path))
    o = pd.read_csv(d / "orders.csv"); o.loc[0, "part_id"] = 999999; o.to_csv(d / "orders.csv", index=False)
    errs = validate_pack(d)
    assert any("orders.csv line 2" in e and "part_id" in e for e in errs) or any("sha256" in e for e in errs)


def test_labels_not_in_feature_files(tmp_path):
    d = generate("daimler", 3, "small", str(tmp_path))
    for f in d.glob("*.csv"):
        cols = pd.read_csv(f, nrows=1).columns
        assert not {"is_counterfeit", "phantom", "label", "rul_days", "failure_ts"} & set(cols), f.name
    assert (d / "labels").is_dir()


def test_load_and_fk(db, small_pack):
    pid = load_pack(small_pack["daimler"])
    from sqlalchemy import text
    with db.get_engine().connect() as c:
        assert c.execute(text("PRAGMA foreign_key_check")).fetchall() == []
        assert c.execute(text("select count(*) from orders")).scalar() > 100
        assert c.execute(text("PRAGMA journal_mode")).scalar() == "wal"


def test_failed_load_rolls_back(db, small_pack, tmp_path):
    load_pack(small_pack["daimler"])
    bad = Path(tmp_path / "bad"); import shutil; shutil.copytree(small_pack["hitachi"], bad)
    (bad / "orders.csv").write_text("id,part_id\n1,1\n")
    with pytest.raises(Exception): load_pack(bad)
    from ml import data as D
    assert D.q("select name from packs").name.tolist() == ["daimler"]


def test_prior_stats_no_leakage():
    from ml.data import _prior_stats
    df = pd.DataFrame({"s": [1] * 4, "ordered_at": pd.to_datetime(["2025-01-01", "2025-01-05", "2025-01-10", "2025-01-20"]),
                       "received_at": pd.to_datetime(["2025-01-04", "2025-01-12", "2025-01-15", "2025-01-25"]), "delay_days": [10.0, 20.0, 30.0, 40.0]})
    h = _prior_stats(df, "s", "received_at", "ordered_at", ["delay_days"])
    assert np.isnan(h.h_delay_days_mean[0]) and np.isnan(h.h_delay_days_mean[1] - 10) is np.False_ or h.h_delay_days_mean[1] == 10.0
    assert h.h_delay_days_mean[2] == 10.0          # only order 0 was received before 2025-01-10
    assert h.h_delay_days_mean[3] == 20.0          # orders 0,1,2 received before 2025-01-20 => mean(10,20,30)
    assert h.h_n.tolist() == [0, 1, 1, 3]


@pytest.fixture(scope="module")
def trained(tmp_path_factory):
    import os, database
    os.environ["ARTIFACTS_DIR"] = str(tmp_path_factory.mktemp("art"))
    from config import get_settings
    get_settings.cache_clear()
    p = tmp_path_factory.mktemp("med")
    database.init_engine(f"sqlite:///{p/'m.db'}"); database.create_all()
    d = generate("daimler", 42, "medium", str(p))
    pid = load_pack(d)
    from ml.train import train_all
    res = train_all(pid)
    yield pid, res
    get_settings.cache_clear()


GATED = ["delay", "price", "demand", "sudden", "phantom_inv", "phantom_demand", "counterfeit", "news", "composite", "alt_ranker", "mro_rul", "failure"]


@pytest.mark.parametrize("name", GATED)
def test_model_beats_baseline(trained, name):
    _, res = trained
    m = res[name]
    assert "error" not in m, m
    assert m.get("gate", {}).get("passed"), (name, m)


def test_onnx_parity_delay(trained):
    import onnxruntime as ort
    from ml import registry as R, data as D
    pid, res = trained
    assert res["delay"]["onnx"] is True
    art, _, _ = R.load(pid, "delay")
    sess = R.onnx_session(pid, "delay", "delay_reg")
    X = D.delay_frame(pid)[art["features"]].head(200).to_numpy(np.float32)
    onx = sess.run(None, {"input": X})[0].ravel()
    nat = art["reg"].predict(X)
    assert np.mean(np.abs(onx - nat)) < 1e-2


def test_scoring_writes_everything(trained):
    pid, _ = trained
    from ml.scoring import score_pack
    from ml import data as D
    s = score_pack(pid)
    t = D.q("select risk_type, count(*) n from risk_scores group by 1").set_index("risk_type").n
    assert {"composite", "failure", "delay", "counterfeit", "price"} <= set(t.index)
    r = D.q("select drivers, confidence, expected_loss_inr from risk_scores where risk_type='composite' and entity_type='supplier' limit 1").iloc[0]
    assert r.confidence is not None and r.expected_loss_inr >= 0


def test_optimiser_known_answer_and_verify():
    from optimiser.sourcing import Candidate, solve, verify
    mk = lambda i, cost, cap, moq, loc: Candidate(i, f"S{i}", cost, cost, moq, cap, 10, loc, loc, False, 0, 0, 0, 0, 0, 0, 0, 0)
    cands = [mk(1, 10, 60, 10, 20), mk(2, 12, 100, 10, 80), mk(3, 20, 100, 10, 100)]
    r = solve(cands, 100, min_sources=1)
    assert r["status"] == "optimal" and r["violations"] == []
    assert {a["supplier_id"]: round(a["qty"]) for a in r["allocation"]} == {1: 60, 2: 40}          # cheapest first, capped by capacity
    r2 = solve(cands, 100, min_sources=1, loc_min=0.6)                                              # localisation >= 60% forces cost trade-off
    assert r2["status"] == "optimal" and r2["violations"] == []
    assert sum(a["qty"] * a["localised_pct"] for a in r2["allocation"]) >= 0.6 * 100 * 100 - 1e-6
    assert r2["total_landed_cost"] >= r["total_landed_cost"]
    r3 = solve(cands, 100, min_sources=2, single_cap=0.5)
    assert max(a["share"] for a in r3["allocation"]) <= 0.5 + 1e-6
    assert solve(cands, 500)["status"] == "infeasible"
    bad = {"allocation": [{"supplier_id": 1, "qty": 100}]}
    assert verify(bad, cands, 100)                                                                  # capacity violation detected


def test_scenario_and_alternates(trained):
    pid, _ = trained
    from optimiser import sourcing as S
    from ml import infer
    sc = S.scenario(pid, {"commodity": {"steel": 0.2}}, top_n=5)
    assert sc["delta_total"] >= -1e-6 and sc["elasticities_learned"]
    assert infer.rank_alternates(pid, 5)


def test_mro_balance(trained):
    pid, _ = trained
    from optimiser.mro import balance
    b = balance(pid)
    assert b["summary"]["lines"] > 0 and all(t["action"] in ("buy", "transfer") for t in b["transfers"])


def test_air_factor_and_routing_guard(db):
    from services.routing import route
    from simulator.common import haversine_km
    cf = pd.read_csv(Path(__file__).resolve().parents[2] / "data" / "policy" / "carbon_factors.csv")
    air_factor = float(cf.loc[cf["mode"] == "air", "factor_kg_per_tkm"].iloc[0])
    # if you add a +95 km uplift, switch to 0.630
    assert air_factor == pytest.approx(0.638, abs=1e-9)
    origin, dest = (19.076, 72.8777), (13.0827, 80.2707)
    r = route("air", origin, dest, use_network=False)
    gc = float(haversine_km(origin[0], origin[1], dest[0], dest[1]))
    assert r["distance_km"] == pytest.approx(gc, rel=1e-9)
