"""Bulk loader: packs/<name>/*.csv -> SQLite. Single transaction; any failure rolls back (previous pack stays)."""
from __future__ import annotations
import json
from pathlib import Path
from typing import Callable
import numpy as np
import pandas as pd
import yaml
from sqlalchemy import delete, insert, select
import models.tables as T
from database import Base, session_scope, create_all
from simulator.validate import validate_pack

CHUNK = 20000
DT = {"orders": ["ordered_at", "promised_at", "received_at"], "demand_history": ["date"], "inventory_ledger": ["ts"], "inventory_snapshots": ["ts"], "price_history": ["date"],
      "commodity_series": ["date"], "events": ["ts"], "mro_assets": ["install_date"], "shipments": ["dispatch_at", "eta"], "labels": ["ts"]}


def _records(df: pd.DataFrame, dtcols=()):
    df = df.copy()
    for c in dtcols:
        if c in df: df[c] = pd.to_datetime(df[c], errors="coerce")
    for c in df.columns:
        if c.endswith("_id") and df[c].dtype.kind == "f":
            df[c] = df[c].astype("Int64")
    df = df.astype(object).where(df.notna(), None)
    recs = df.to_dict("records")
    for r in recs:
        for k, v in r.items():
            if isinstance(v, pd.Timestamp): r[k] = v.to_pydatetime(warn=False)
            elif isinstance(v, (np.integer,)): r[k] = int(v)
            elif v is pd.NA: r[k] = None
            elif isinstance(v, (np.floating,)): r[k] = float(v)
            elif isinstance(v, np.bool_): r[k] = bool(v)
    return recs


def _bulk(s, table, recs):
    for i in range(0, len(recs), CHUNK):
        s.execute(insert(table), recs[i:i + CHUNK])


def clear_pack_rows(s, pack_id: int):
    vids = [v for (v,) in s.execute(select(T.Vehicle.id).where(T.Vehicle.pack_id == pack_id))]
    if vids:
        s.execute(delete(T.VehiclePosition).where(T.VehiclePosition.vehicle_id.in_(vids)))
    for tbl in reversed(Base.metadata.sorted_tables):
        if tbl.name != "packs" and "pack_id" in tbl.c:
            s.execute(delete(tbl).where(tbl.c.pack_id == pack_id))
    s.execute(delete(T.Pack).where(T.Pack.id == pack_id))


def load_pack(path, progress: Callable[[float, str], None] | None = None, replace_active: bool = True) -> int:
    path = Path(path); prog = progress or (lambda p, m: None)
    errs = validate_pack(path)
    if errs:
        raise ValueError("pack validation failed:\n" + "\n".join(errs[:20]))
    create_all()
    meta = yaml.safe_load((path / "pack.yaml").read_text())
    manifest = json.loads((path / "manifest.json").read_text()) if (path / "manifest.json").exists() else {}
    rd = lambda n, **kw: pd.read_csv(path / f"{n}.csv", **kw)
    with session_scope() as s:
        if replace_active:
            for (pid,) in list(s.execute(select(T.Pack.id))):
                clear_pack_rows(s, pid)
        pack = T.Pack(name=meta["name"], seed=meta["seed"], size=meta["size"], display_name=meta["display_name"], sector=meta["sector"], currency=meta["currency"], synthetic=True, status="active",
                      config={"as_of": meta["as_of"], "policy_refs": meta["policy_refs"], "products": meta["products"], "disclaimer": meta["disclaimer"], "manifest_sha256": manifest.get("manifest_sha256")})
        s.add(pack); s.flush(); pid = pack.id
        src = {"source": "synthetic-simulator", "pack": meta["name"], "seed": meta["seed"]}
        steps = ["locations", "suppliers", "parts", "bom", "supplier_links", "lanes", "supplier_parts", "orders", "demand_history", "inventory_ledger", "inventory_snapshots", "price_history", "commodity_series",
                 "mro_assets", "mro_stock", "content_declarations", "compliance_rules", "carbon_factors", "events", "vehicles", "shipments", "labels"]
        for n, name in enumerate(steps):
            prog(n / len(steps), f"loading {name}")
            f = path / f"{name}.csv"
            if name == "labels":
                recs = []
                for lf in sorted((path / "labels").glob("*.csv")):
                    d = pd.read_csv(lf); d["detail"] = d.detail.map(json.loads); d["ts"] = d.ts.replace("", np.nan)
                    recs += _records(d, DT["labels"])
                for r in recs: r["pack_id"] = pid
                _bulk(s, T.Label.__table__, recs); continue
            if not f.exists():
                continue
            df = rd(name)
            tbl = getattr(T, {"bom": "Bom", "supplier_links": "SupplierLink", "supplier_parts": "SupplierPart", "inventory_ledger": "InventoryLedger", "inventory_snapshots": "InventorySnapshot", "demand_history": "DemandHistory",
                              "price_history": "PriceHistory", "commodity_series": "CommoditySeries", "mro_assets": "MroAsset", "mro_stock": "MroStock", "content_declarations": "ContentDeclaration", "compliance_rules": "ComplianceRule",
                              "carbon_factors": "CarbonFactor", "events": "Event"}.get(name, name[:-1].capitalize() if name != "vehicles" else "Vehicle"))
            tbl = tbl.__table__ if hasattr(tbl, "__table__") else tbl
            if name == "locations":
                df["source_metadata"] = df.synthetic.map(lambda x: {**src, "synthetic": bool(x)}); df = df.drop(columns=["synthetic"])
            elif name == "suppliers":
                df["source_metadata"] = df.is_importer.map(lambda x: {**src, "import": bool(x)}); df = df.drop(columns=["is_importer"])
                for c in ("capabilities", "certs"): df[c] = df[c].map(json.loads)
            elif name == "parts":
                df["source_metadata"] = [{**src, "level": int(a), "monthly_volume": float(b)} for a, b in zip(df.level, df.monthly_volume)]; df = df.drop(columns=["level", "monthly_volume"])
            elif name == "lanes":
                df["route_polyline"] = df.route_polyline.map(json.loads)
            elif name == "mro_assets":
                df["features"] = df.features.map(json.loads)
            elif name == "carbon_factors":
                s.execute(delete(T.CarbonFactor)); df = df.rename(columns={"year": "year"})
            elif name == "compliance_rules":
                df["needs_review"] = df.needs_review.astype(bool); df["is_default"] = df.is_default.astype(bool)
            recs = _records(df, DT.get(name, ()))
            if name in ("locations", "suppliers", "parts", "bom", "supplier_links", "lanes", "supplier_parts", "orders", "demand_history", "inventory_ledger", "inventory_snapshots", "price_history",
                        "mro_assets", "mro_stock", "content_declarations", "compliance_rules", "events", "vehicles", "shipments", "commodity_series"):
                for r in recs: r["pack_id"] = pid
            if name in ("locations", "suppliers", "parts", "mro_assets", "mro_stock", "vehicles", "shipments", "events", "supplier_links", "supplier_parts", "lanes", "bom", "orders", "content_declarations", "compliance_rules"):
                pass
            if name == "vehicles":
                for r in recs: r["last_position_at"] = T.utcnow()
            if name == "orders":
                for r in recs: r.setdefault("status", "open")
            _bulk(s, tbl, recs)
        prog(1.0, "loaded")
        return pid
