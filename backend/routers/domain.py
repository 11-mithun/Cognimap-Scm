from __future__ import annotations
import json
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from database import get_db
from deps import Principal, active_pack, require
from ml import data as D, infer, registry as R
from models.tables import Alert, AnomalyCase, ModelRegistry, Pack, utcnow
from optimiser import mro as MRO, sourcing as S
from services import business as B, carbon as C, copilot as CP
from services.events import broker
from services.security import audit

from ratelimit import limiter, COPILOT
router = APIRouter(prefix="/api")
viewer, analyst, planner = require("viewer"), require("analyst"), require("planner")


# ---------------- risk / control tower
@router.get("/risk/summary")
def summary(pk: Pack = Depends(active_pack), p: Principal = Depends(viewer)):
    t = D.q("select count(*) n, sum(expected_loss_inr) el from risk_scores where pack_id=:p and entity_type='supplier' and risk_type='composite'", p=pk.id).iloc[0]
    o = D.q("select count(*) n, avg(case when delay_days<=2 then 1.0 else 0 end) otif, avg(delay_days) d from orders where pack_id=:p and received_at is not null and ordered_at >= date((select max(ordered_at) from orders where pack_id=:p), '-90 day')", p=pk.id).iloc[0]
    sh = D.q("select status, count(*) n, avg(predicted_delay_days) d from shipments where pack_id=:p group by status", p=pk.id)
    al = D.q("select severity, count(*) n from alerts where pack_id=:p and status='open' group by severity", p=pk.id)
    cases = D.q("select kind, count(*) n from anomaly_cases where pack_id=:p and status='open' group by kind", p=pk.id)
    top = D.q("""select s.id, s.name, r.score, r.expected_loss_inr el, r.confidence from risk_scores r join suppliers s on s.id=r.entity_id where r.pack_id=:p and r.entity_type='supplier' and r.risk_type='composite' order by el desc limit 8""", p=pk.id)
    trend = D.q("select substr(ordered_at,1,7) m, avg(delay_days) delay, avg(case when delay_days<=2 then 1.0 else 0 end) otif from orders where pack_id=:p and received_at is not null group by 1 order by 1", p=pk.id)
    return {"expected_loss_inr": float(t.el) if t.el is not None and t.el == t.el else 0.0, "suppliers_scored": int(t.n), "otif_90d": float(o.otif) if o.otif is not None and o.otif == o.otif else 0.0, "avg_delay_90d": float(o.d) if o.d is not None and o.d == o.d else 0.0, "shipments": B.records(sh), "alerts": B.records(al), "cases": B.records(cases), "top_risks": B.records(top), "trend": B.records(trend)}


@router.get("/risk/scores")
def scores(entity_type: str = Query("supplier", pattern="^(supplier|part|lane|location)$"), risk_type: str = Query("composite", pattern="^(composite|failure|delay|counterfeit|price|news)$"), top: int = Query(50, le=500), pk: Pack = Depends(active_pack), p: Principal = Depends(viewer)):
    rows = B.records(D.q("select entity_id, score, confidence, expected_loss_inr, drivers, model_version, ts from risk_scores where pack_id=:p and entity_type=:e and risk_type=:r order by coalesce(expected_loss_inr,0) desc, score desc limit :n", p=pk.id, e=entity_type, r=risk_type, n=top))
    return [{**r, "drivers": B.jl(r["drivers"]) if r["drivers"] else []} for r in rows]


@router.get("/risk/entity/{etype}/{eid}")
def entity(etype: str, eid: int, pk: Pack = Depends(active_pack), p: Principal = Depends(viewer)):
    if etype not in ("supplier", "part", "lane", "location"): raise HTTPException(422, "bad entity type")
    r = D.q("select risk_type, score, confidence, expected_loss_inr, drivers, model_version from risk_scores where pack_id=:p and entity_type=:e and entity_id=:i", p=pk.id, e=etype, i=eid)
    return [{**x, "drivers": B.jl(x["drivers"]) if x["drivers"] else []} for x in B.records(r)]


@router.get("/alerts")
def alerts(status: str = Query("open", pattern="^(open|ack|resolved|all)$"), pk: Pack = Depends(active_pack), p: Principal = Depends(viewer)):
    w = "" if status == "all" else " and status=:s"
    return B.records(D.q(f"select id, severity, title, body, entity_type, entity_id, impact_inr, suggested_action, status, ts from alerts where pack_id=:p{w} order by impact_inr desc limit 200", p=pk.id, s=status))


class AlertPatch(BaseModel):
    status: str = Field(pattern="^(open|ack|resolved)$")


@router.patch("/alerts/{aid}")
def alert_patch(aid: int, body: AlertPatch, request: Request, pk: Pack = Depends(active_pack), p: Principal = Depends(planner), db: Session = Depends(get_db)):
    a = db.get(Alert, aid)
    if not a or a.pack_id != pk.id: raise HTTPException(404, "not found")
    a.status = body.status; db.commit(); audit(db, p.id, "alert.update", str(aid), request.client.host if request.client else None, {"status": body.status}); broker.publish("alert.updated", {"id": aid, "status": a.status}); return {"ok": True}


@router.get("/news")
def news(pk: Pack = Depends(active_pack), p: Principal = Depends(viewer), limit: int = Query(30, le=100)):
    return B.records(D.q("select id, kind, text, tone, severity, ts, location_id, lat, lon from events where pack_id=:p and kind in ('news','port','weather') order by ts desc limit :n", p=pk.id, n=limit))


@router.get("/models")
def models(pk: Pack = Depends(active_pack), p: Principal = Depends(analyst), db: Session = Depends(get_db)):
    rows = db.scalars(select(ModelRegistry).where(ModelRegistry.pack_id == pk.id, ModelRegistry.status == "active").order_by(ModelRegistry.name)).all()
    return [{"name": m.name, "version": m.version, "trained_at": m.trained_at, "metrics": m.metrics, "data_hash": m.data_hash} for m in rows]


@router.get("/models/history")
def model_history(pk: Pack = Depends(active_pack), p: Principal = Depends(analyst), db: Session = Depends(get_db)):
    rows = db.scalars(select(ModelRegistry).where(ModelRegistry.pack_id == pk.id).order_by(ModelRegistry.trained_at.desc()).limit(120)).all()
    return [{"name": m.name, "version": m.version, "status": m.status, "trained_at": m.trained_at, "gate": (m.metrics or {}).get("gate"), "data_hash": m.data_hash} for m in rows]


# ---------------- sourcing
@router.get("/parts")
def parts(q: str = Query("", max_length=60), pk: Pack = Depends(active_pack), p: Principal = Depends(viewer)): return B.part_search(pk.id, q)


@router.get("/sourcing/alternates")
def alternates(part_id: int, pk: Pack = Depends(active_pack), p: Principal = Depends(analyst)): return infer.rank_alternates(pk.id, part_id)


class CompareIn(BaseModel):
    part_id: int; qty: float = Field(gt=0, le=1e8); current_supplier: int; alt_supplier: int


@router.post("/sourcing/compare")
def compare(body: CompareIn, pk: Pack = Depends(active_pack), p: Principal = Depends(analyst)): return S.lot_compare(pk.id, body.part_id, body.qty, body.current_supplier, body.alt_supplier)


class OptIn(BaseModel):
    part_id: int; demand: float = Field(gt=0, le=1e8); scheme: str | None = Field(None, pattern="^[A-Z_]{3,16}$"); min_sources: int = Field(2, ge=1, le=5); max_lead_days: float | None = Field(None, gt=0, le=365)
    localisation_min_pct: float | None = Field(None, ge=0, le=100); indigenous_min_pct: float | None = Field(None, ge=0, le=100)
    max_failure_pct: float | None = Field(None, ge=0, le=100); carbon_weight: float = Field(1, ge=0, le=5)


@router.post("/sourcing/optimise")
def optimise(body: OptIn, pk: Pack = Depends(active_pack), p: Principal = Depends(planner)):
    return S.optimise_part(pk.id, body.part_id, body.demand, body.scheme, body.min_sources, body.max_lead_days, body.localisation_min_pct, body.indigenous_min_pct, max_failure=None if body.max_failure_pct is None else body.max_failure_pct / 100, carbon_weight=body.carbon_weight)


class ScenIn(BaseModel):
    close_port: int | None = None; steel_pct: float = Field(0.0, ge=-0.5, le=1.0); commodity: dict[str, float] | None = None; lose_supplier: int | None = None; top_n: int = Field(10, ge=3, le=25)


@router.post("/sourcing/scenario")
def scenario(body: ScenIn, pk: Pack = Depends(active_pack), p: Principal = Depends(analyst)):
    sh = {}
    com = dict(body.commodity or {})
    if body.steel_pct: com["steel"] = body.steel_pct
    if com: sh["commodity"] = com
    if body.close_port: sh["close_port"] = body.close_port
    if body.lose_supplier: sh["lose_supplier"] = body.lose_supplier
    return S.scenario(pk.id, sh, body.top_n)


@router.get("/sourcing/vendors")
def vendors(pk: Pack = Depends(active_pack), p: Principal = Depends(viewer)): return B.vendor_scorecards(pk.id)


@router.get("/sourcing/spend")
def spend(by: str = Query("category", pattern="^(category|supplier|month|plant)$"), pk: Pack = Depends(active_pack), p: Principal = Depends(viewer)): return B.spend(pk.id, by)


@router.get("/sourcing/price-forecast")
def price(part_id: int, pk: Pack = Depends(active_pack), p: Principal = Depends(analyst)): return B.price_forecast(pk.id, part_id)


# ---------------- inventory
@router.get("/inventory/health")
def inv_health(pk: Pack = Depends(active_pack), p: Principal = Depends(viewer)): return B.inventory_health(pk.id)


class CasePatch(BaseModel):
    status: str = Field(pattern="^(open|investigating|resolved|dismissed)$"); assignee: str | None = Field(None, max_length=64); resolution: str | None = Field(None, max_length=1000)


@router.patch("/inventory/cases/{cid}")
def case_patch(cid: int, body: CasePatch, request: Request, pk: Pack = Depends(active_pack), p: Principal = Depends(planner), db: Session = Depends(get_db)):
    c = db.get(AnomalyCase, cid)
    if not c or c.pack_id != pk.id: raise HTTPException(404, "not found")
    c.status, c.assignee, c.resolution = body.status, body.assignee or c.assignee, body.resolution or c.resolution; db.commit()
    audit(db, p.id, "case.update", str(cid), request.client.host if request.client else None, body.model_dump()); broker.publish("inventory.flag", {"id": cid, "status": c.status}); return {"ok": True}


@router.get("/inventory/part/{part_id}")
def inv_part(part_id: int, pk: Pack = Depends(active_pack), p: Principal = Depends(viewer)):
    led = D.q("select ts, txn_type, qty, system_balance from inventory_ledger where pack_id=:p and part_id=:i order by ts", p=pk.id, i=part_id)
    snaps = D.q("select ts, system_qty, counted_qty from inventory_snapshots where pack_id=:p and part_id=:i order by ts", p=pk.id, i=part_id)
    dem = D.weekly_demand(pk.id); dem = dem[dem.part_id == part_id]
    return {"ledger": B.records(led.tail(400)), "snapshots": B.records(snaps), "demand": B.records(dem.assign(wk=dem.wk.astype(str)))}


# ---------------- MRO
@router.get("/mro/assets")
def mro_assets(pk: Pack = Depends(active_pack), p: Principal = Depends(viewer)):
    r = infer.rul(pk.id)
    a = D.q("select a.id asset_id, a.name, a.type, a.install_date, l.name location from mro_assets a join locations l on l.id=a.location_id where a.pack_id=:p", p=pk.id)
    return B.records(a.merge(r[["asset_id", "rul_days", "p_fail90"]], on="asset_id", how="left").sort_values("p_fail90", ascending=False)) if len(r) else B.records(a)


@router.get("/mro/balance")
def mro_balance(pk: Pack = Depends(active_pack), p: Principal = Depends(analyst)): return MRO.balance(pk.id)


# ---------------- compliance / traceability / carbon
@router.get("/compliance/matrix")
def comp(scheme: str | None = Query(None, pattern="^[A-Z_]{3,16}$"), pk: Pack = Depends(active_pack), p: Principal = Depends(viewer)): return B.compliance_matrix(pk.id, scheme)


@router.get("/compliance/closing-moves")
def closing(part_id: int, scheme: str = Query(..., pattern="^[A-Z_]{3,16}$"), pk: Pack = Depends(active_pack), p: Principal = Depends(analyst)): return B.closing_moves(pk.id, part_id, scheme)


@router.get("/traceability/{part_id}")
def trace(part_id: int, pk: Pack = Depends(active_pack), p: Principal = Depends(viewer)): return B.traceability(pk.id, part_id)


@router.get("/carbon/summary")
def carbon_summary(pk: Pack = Depends(active_pack), p: Principal = Depends(viewer)):
    df = D.q("""select l.id, a.name o, b.name d, l.mode, l.distance_km, sum(o.qty) qty, count(*) n from orders o join lanes l on l.id=o.lane_id join locations a on a.id=l.origin_loc_id join locations b on b.id=l.dest_loc_id
                where o.pack_id=:p and o.ordered_at >= date((select max(ordered_at) from orders where pack_id=:p), '-365 day') group by l.id""", p=pk.id)
    if df.empty: return {"by_mode": [], "total_co2e_t": 0, "top_lanes": []}
    df["co2e_kg"] = [C.lot_carbon(r.distance_km, r.mode, r.qty)["co2e_kg"] for r in df.itertuples()]
    bym = df.groupby("mode").agg(co2e_kg=("co2e_kg", "sum"), lots=("n", "sum"), lanes=("id", "count")).reset_index()
    return {"by_mode": B.records(bym), "total_co2e_t": float(df.co2e_kg.sum() / 1000), "top_lanes": B.records(df.sort_values("co2e_kg", ascending=False).head(10)[["o", "d", "mode", "distance_km", "co2e_kg"]]), "factors_source": "data/policy/carbon_factors.csv"}


class LotIn(BaseModel):
    distance_km: float = Field(gt=0, le=30000); mode: str = Field(pattern="^(road|rail|sea|air)$"); qty: float = Field(gt=0, le=1e8)


@router.post("/carbon/lot")
def carbon_lot(body: LotIn, p: Principal = Depends(viewer)): return C.lot_carbon(body.distance_km, body.mode, body.qty)


# ---------------- analytics studio (whitelisted datasets, no raw SQL)
DATASETS = {
    "orders": {"sql": "select o.id, substr(o.ordered_at,1,7) month, o.status, p.category, s.name supplier, l.mode, o.qty, o.qty*o.unit_price spend, o.delay_days, o.reject_pct, o.weather_idx from orders o join parts p on p.id=o.part_id join suppliers s on s.id=o.supplier_id left join lanes l on l.id=o.lane_id where o.pack_id=:p",
               "dims": ["month", "status", "category", "supplier", "mode"], "metrics": ["qty", "spend", "delay_days", "reject_pct", "weather_idx"]},
    "risk": {"sql": "select r.risk_type, r.entity_type, s.name supplier, s.tier, s.category, r.score, r.expected_loss_inr from risk_scores r left join suppliers s on s.id=r.entity_id and r.entity_type='supplier' where r.pack_id=:p",
             "dims": ["risk_type", "entity_type", "supplier", "tier", "category"], "metrics": ["score", "expected_loss_inr"]},
    "suppliers": {"sql": "select name, tier, category, financial_proxy, indigenous_pct, broker_flag from suppliers where pack_id=:p", "dims": ["tier", "category", "broker_flag"], "metrics": ["financial_proxy", "indigenous_pct"]},
    "demand": {"sql": "select substr(d.date,1,7) month, p.category, d.demand_qty, d.order_qty from demand_history d join parts p on p.id=d.part_id where d.pack_id=:p", "dims": ["month", "category"], "metrics": ["demand_qty", "order_qty"]},
}


@router.get("/analytics/datasets")
def datasets(p: Principal = Depends(analyst)): return {k: {"dims": v["dims"], "metrics": v["metrics"]} for k, v in DATASETS.items()}


class QueryIn(BaseModel):
    dataset: str; dim: str; metric: str; agg: str = Field("sum", pattern="^(sum|mean|count|max|min)$"); limit: int = Field(50, ge=1, le=500); dim2: str | None = None


@router.post("/analytics/query")
def aquery(body: QueryIn, pk: Pack = Depends(active_pack), p: Principal = Depends(analyst)):
    ds = DATASETS.get(body.dataset)
    if not ds or body.dim not in ds["dims"] or body.metric not in ds["metrics"] or (body.dim2 and body.dim2 not in ds["dims"]): raise HTTPException(422, "unknown dataset/dimension/metric")
    df = D.q(ds["sql"], p=pk.id); keys = [body.dim] + ([body.dim2] if body.dim2 else [])
    g = df.groupby(keys, dropna=False)[body.metric].agg(body.agg).reset_index().rename(columns={body.metric: "value"}).sort_values(keys[0] if body.dim in ("month",) else "value", ascending=body.dim in ("month",)).head(body.limit)
    return {"rows": B.records(g), "dim": body.dim, "metric": body.metric, "agg": body.agg}


# ---------------- copilot
class ChatIn(BaseModel):
    message: str = Field(min_length=2, max_length=1500)


@router.post("/copilot/chat")
@limiter.limit(COPILOT)
def chat(body: ChatIn, request: Request, pk: Pack = Depends(active_pack), p: Principal = Depends(analyst), db: Session = Depends(get_db)):
    ver = str(db.scalar(select(ModelRegistry.version).where(ModelRegistry.pack_id == pk.id).order_by(ModelRegistry.id.desc())))
    res = CP.answer(pk.id, body.message, f"{pk.loaded_at.isoformat()}:{ver}")
    audit(db, p.id, "copilot.query", body.message[:90], request.client.host if request.client else None, {"tool": res["citations"][0]["tool"], "mode": res["mode"]})
    return res


@router.get("/copilot/status")
def cp_status(p: Principal = Depends(viewer)): return {"llm_available": CP.llm_available(), "tools": {k: v[2] for k, v in CP.TOOLS.items()}, "encoder": CP.rag.encoder_name()}
