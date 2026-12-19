"""Pack validation: pack.yaml (Pydantic) + CSV schema, FK and bounds checks with line-level errors."""
from __future__ import annotations
import json
from pathlib import Path
import pandas as pd
import yaml
from pydantic import BaseModel, Field, ValidationError
from simulator.common import in_india


class PackYaml(BaseModel):
    name: str = Field(pattern=r"^[a-z0-9_\-]{2,32}$")
    display_name: str
    sector: str
    currency: str = "INR"
    synthetic: bool = True
    seed: int = 0
    size: str = "small"
    as_of: str
    policy_refs: list[str] = []
    products: list[str] = []
    disclaimer: str
    fx_note: str | None = None


REQUIRED = {
    "locations": ["id", "code", "type", "name", "lat", "lon"],
    "suppliers": ["id", "name", "tier", "location_id"],
    "parts": ["id", "sku", "name", "category", "criticality"],
    "bom": ["parent_part_id", "child_part_id", "qty"],
    "supplier_parts": ["id", "supplier_id", "part_id", "price", "lead_time_days"],
    "lanes": ["id", "origin_loc_id", "dest_loc_id", "mode", "distance_km"],
    "orders": ["id", "part_id", "supplier_id", "plant_id", "qty", "ordered_at", "promised_at"],
}
FKS = [("suppliers", "location_id", "locations"), ("supplier_parts", "supplier_id", "suppliers"), ("supplier_parts", "part_id", "parts"),
       ("bom", "parent_part_id", "parts"), ("bom", "child_part_id", "parts"), ("lanes", "origin_loc_id", "locations"), ("lanes", "dest_loc_id", "locations"),
       ("orders", "part_id", "parts"), ("orders", "supplier_id", "suppliers"), ("orders", "plant_id", "locations"),
       ("demand_history", "part_id", "parts"), ("inventory_ledger", "part_id", "parts"), ("inventory_ledger", "location_id", "locations"),
       ("price_history", "supplier_part_id", "supplier_parts"), ("mro_assets", "location_id", "locations"), ("mro_stock", "part_id", "parts"),
       ("content_declarations", "part_id", "parts"), ("content_declarations", "supplier_id", "suppliers"), ("shipments", "order_id", "orders")]


def validate_pack(path: Path) -> list[str]:
    path = Path(path); errs: list[str] = []
    try:
        PackYaml(**yaml.safe_load((path / "pack.yaml").read_text()))
    except (ValidationError, FileNotFoundError, yaml.YAMLError) as e:
        return [f"pack.yaml: {e}"]
    frames: dict[str, pd.DataFrame] = {}
    for t, cols in REQUIRED.items():
        f = path / f"{t}.csv"
        if not f.exists():
            errs.append(f"{t}.csv: missing"); continue
        df = pd.read_csv(f, nrows=None); frames[t] = df
        for c in cols:
            if c not in df.columns:
                errs.append(f"{t}.csv: missing column '{c}'")
            elif df[c].isna().any():
                errs.append(f"{t}.csv line {int(df[c].isna().idxmax()) + 2}: null in required column '{c}'")
    if errs:
        return errs
    L = frames["locations"]
    for i, r in L.iterrows():
        if not in_india(r.lat, r.lon):
            errs.append(f"locations.csv line {i + 2}: ({r.lat},{r.lon}) outside India bounds")
    if L.id.duplicated().any():
        errs.append("locations.csv: duplicate id")
    if frames["parts"].sku.duplicated().any():
        errs.append("parts.csv: duplicate sku")
    for t, col, ref in FKS:
        f = path / f"{t}.csv"
        if t in frames: df = frames[t]
        elif f.exists(): df = pd.read_csv(f, usecols=[col])
        else: continue
        refdf = frames.get(ref) if ref in frames else pd.read_csv(path / f"{ref}.csv", usecols=["id"])
        bad = ~df[col].dropna().isin(refdf["id"])
        if bad.any():
            errs.append(f"{t}.csv line {int(bad.idxmax()) + 2}: {col}={df[col][bad.idxmax()]} not found in {ref}")
    o = frames["orders"]
    if (pd.to_datetime(o.promised_at) < pd.to_datetime(o.ordered_at)).any():
        errs.append("orders.csv: promised_at before ordered_at")
    m = path / "manifest.json"
    if m.exists():
        from simulator.common import sha256_file
        for name, info in json.loads(m.read_text())["files"].items():
            if (path / name).exists() and sha256_file(path / name) != info["sha256"]:
                errs.append(f"{name}: sha256 mismatch with manifest")
    return errs
