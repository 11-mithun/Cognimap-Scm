"""Demo Mode snapshot: python -m export.snapshot [--out ../frontend/public/demo-snapshot.json]
Exports the read-only API responses the UI needs (generated through the real service layer) so the Vercel frontend works with the backend offline."""
from __future__ import annotations
import argparse, json
from pathlib import Path
from ml import data as D, infer
from routers import domain
from services import business as B, packs as PK
from optimiser import mro as MRO
from database import session_scope
from models.tables import Pack, ModelRegistry
from sqlalchemy import select


def build(pid: int) -> dict:
    s: dict = {}
    s["/meta"] = {**B.pack_summary(pid), "feeds": [], "packs": PK.available_packs(), "benchmarks": {}}
    s["/auth/me"] = {"id": 0, "email": "offline-snapshot", "role": "viewer"}
    nodes = B.nodes(pid); s["/network/nodes"] = nodes
    s["/network/lanes"] = B.records(D.q("""select l.id, l.origin_loc_id o, l.dest_loc_id d, l.mode, l.distance_km, l.route_source, r.score delay_risk, coalesce(a.refined_lat,a.lat) olat, coalesce(a.refined_lon,a.lon) olon, coalesce(b.refined_lat,b.lat) dlat, coalesce(b.refined_lon,b.lon) dlon
        from lanes l join locations a on a.id=l.origin_loc_id join locations b on b.id=l.dest_loc_id left join risk_scores r on r.entity_type='lane' and r.entity_id=l.id and r.risk_type='delay' and r.pack_id=l.pack_id where l.pack_id=:p""", p=pid))
    s["/network/shipments"] = B.records(D.q("select s.id, s.status, s.cargo, s.quantity, s.priority, s.eta, s.progress, s.lat, s.lon, s.predicted_delay_days, s.distance_remaining_km, s.next_checkpoint, s.vehicle_id, s.lane_id, s.origin_loc_id, s.dest_loc_id from shipments s where s.pack_id=:p", p=pid))
    s["/network/vehicles"] = B.records(D.q("select id, reg_no, type, driver, status, icon, lat, lon, heading, speed, position_source, last_position_at, illustrative from vehicles where pack_id=:p", p=pid))
    for n in nodes[:300]:
        s[f"/network/nodes/{n['id']}"] = B.node_panel(pid, n["id"])
    class P:  # principal stub for direct calls
        id, role = 0, "viewer"
    pk = type("PK", (), {"id": pid})()
    s["/risk/summary"] = domain.summary(pk, P())
    s["/alerts?status=open"] = domain.alerts("open", pk, P())
    s["/news?limit=15"] = domain.news(pk, P(), 15); s["/news?limit=60"] = domain.news(pk, P(), 60)
    for rt in ("composite", "failure", "delay", "counterfeit", "price"):
        s[f"/risk/scores?entity_type=supplier&risk_type={rt}&top=60"] = domain.scores("supplier", rt, 60, pk, P())
    s["/sourcing/vendors"] = B.vendor_scorecards(pid)
    for by in ("category", "supplier", "month", "plant"): s[f"/sourcing/spend?by={by}"] = B.spend(pid, by)
    s["/parts?q="] = B.part_search(pid, "")
    s["/inventory/health"] = B.inventory_health(pid)
    s["/mro/assets"] = domain.mro_assets(pk, P()); s["/mro/balance"] = MRO.balance(pid)
    s["/compliance/matrix"] = B.compliance_matrix(pid); s["/carbon/summary"] = domain.carbon_summary(pk, P())
    with session_scope() as db:
        s["/models"] = [{"name": m.name, "version": m.version, "trained_at": str(m.trained_at), "metrics": m.metrics, "data_hash": m.data_hash} for m in db.scalars(select(ModelRegistry).where(ModelRegistry.pack_id == pid, ModelRegistry.status == "active"))]
    return json.loads(json.dumps(s, default=str))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--out", default=str(Path(__file__).resolve().parents[2] / "frontend" / "public" / "demo-snapshot.json")); a = ap.parse_args()
    pid = PK.active_pack_id()
    if not pid: raise SystemExit("no active pack loaded")
    snap = build(pid); Path(a.out).write_text(json.dumps(snap, separators=(",", ":")))
    print(f"snapshot: {len(snap)} endpoints, {Path(a.out).stat().st_size/1e6:.2f} MB -> {a.out}")


if __name__ == "__main__":
    main()
