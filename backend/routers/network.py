from __future__ import annotations
import json
from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from database import get_db
from deps import Principal, active_pack, current_user, device_or_planner, require
from ml import data as D
from models.tables import Lane, Location, Pack, Shipment, Vehicle, VehiclePosition, utcnow
from services import business as B, routing
from services.events import broker
from services.security import audit, make_device_token

router = APIRouter(prefix="/api")
EDITABLE_TYPES = {"supplier_site", "warehouse", "dark_wh", "mro_depot", "origin", "plant", "office", "rnd", "data_centre"}


@router.get("/network/nodes")
def nodes(types: str | None = None, pk: Pack = Depends(active_pack), p: Principal = Depends(require("viewer"))):
    return B.nodes(pk.id, [t for t in types.split(",") if t.replace("_", "").isalnum()] if types else None)


@router.get("/network/nodes/{loc_id}")
def node(loc_id: int, pk: Pack = Depends(active_pack), p: Principal = Depends(require("viewer"))):
    r = B.node_panel(pk.id, loc_id)
    if not r: raise HTTPException(404, "not found")
    return r


@router.get("/network/lanes")
def lanes(pk: Pack = Depends(active_pack), p: Principal = Depends(require("viewer"))):
    df = D.q("""select l.id, l.origin_loc_id o, l.dest_loc_id d, l.mode, l.distance_km, l.route_source, l.route_polyline, r.score delay_risk, coalesce(a.refined_lat,a.lat) olat, coalesce(a.refined_lon,a.lon) olon, coalesce(b.refined_lat,b.lat) dlat, coalesce(b.refined_lon,b.lon) dlon
                from lanes l join locations a on a.id=l.origin_loc_id join locations b on b.id=l.dest_loc_id left join risk_scores r on r.entity_type='lane' and r.entity_id=l.id and r.risk_type='delay' and r.pack_id=l.pack_id where l.pack_id=:p""", p=pk.id)
    rows = B.records(df)
    for row in rows:
        raw = row.get("route_polyline")
        try:
            row["path"] = json.loads(raw) if isinstance(raw, str) else raw
        except (ValueError, TypeError):
            row["path"] = None
        row.pop("route_polyline", None)
    return rows


@router.get("/network/shipments")
def shipments(pk: Pack = Depends(active_pack), p: Principal = Depends(require("viewer"))):
    return B.records(D.q("select s.id, s.status, s.cargo, s.quantity, s.priority, s.eta, s.progress, s.lat, s.lon, s.predicted_delay_days, s.distance_remaining_km, s.next_checkpoint, s.vehicle_id, s.lane_id, s.origin_loc_id, s.dest_loc_id from shipments s where s.pack_id=:p", p=pk.id))


@router.get("/network/vehicles")
def vehicles(pk: Pack = Depends(active_pack), p: Principal = Depends(require("viewer"))):
    return B.records(D.q("select id, reg_no, type, driver, status, icon, lat, lon, heading, speed, position_source, last_position_at, illustrative from vehicles where pack_id=:p", p=pk.id))


class VehicleIn(BaseModel):
    reg_no: str = Field(min_length=3, max_length=24, pattern=r"^[A-Za-z0-9\- ]+$"); type: str = Field("truck", pattern="^(truck|van|rail|ship|air)$"); driver: str | None = Field(None, max_length=64)
    lat: float = Field(ge=6, le=37.5); lon: float = Field(ge=68, le=98); icon: str = "truck"; cargo: str | None = Field(None, max_length=96); quantity: float | None = Field(None, ge=0, le=1e8)
    origin_loc_id: int | None = None; dest_loc_id: int | None = None; priority: str = Field("normal", pattern="^(low|normal|high)$")


@router.post("/network/vehicles")
def vehicle_add(body: VehicleIn, request: Request, pk: Pack = Depends(active_pack), p: Principal = Depends(require("planner")), db: Session = Depends(get_db)):
    rt = o = d = None
    if body.origin_loc_id and body.dest_loc_id:
        o, d = db.get(Location, body.origin_loc_id), db.get(Location, body.dest_loc_id)
        if not o or not d or o.pack_id != pk.id or d.pack_id != pk.id: raise HTTPException(422, "bad origin/destination")
        rt = routing.route("road", (o.lat, o.lon), (d.lat, d.lon))   # before any write on this session: avoids SQLite writer contention
    v = Vehicle(pack_id=pk.id, reg_no=body.reg_no.upper(), type=body.type, driver=body.driver, status="in_transit" if body.dest_loc_id else "idle", icon=body.icon, lat=body.lat, lon=body.lon, position_source="manual", illustrative=False)
    db.add(v); db.flush(); sh = None
    if rt:
        dur = rt["duration_s"] / 86400
        sh = Shipment(pack_id=pk.id, vehicle_id=v.id, origin_loc_id=o.id, dest_loc_id=d.id, status="in_transit", cargo=body.cargo, quantity=body.quantity, priority=body.priority, dispatch_at=utcnow(), eta=utcnow() + timedelta(days=dur),
                      distance_remaining_km=rt["distance_km"], lat=body.lat, lon=body.lon, next_checkpoint=d.name, progress=0.0)
        db.add(sh)
    db.commit(); audit(db, p.id, "vehicle.add", v.reg_no, request.client.host if request.client else None)
    broker.publish("vehicle.updated", {"id": v.id, "lat": v.lat, "lon": v.lon, "created": True})
    return {"id": v.id, "shipment_id": sh.id if sh else None}


class VehiclePatch(BaseModel):
    reg_no: str | None = Field(None, max_length=24, pattern=r"^[A-Za-z0-9\- ]+$"); driver: str | None = Field(None, max_length=64); status: str | None = Field(None, pattern="^(planned|in_transit|idle|maintenance)$")
    icon: str | None = Field(None, max_length=16); lat: float | None = Field(None, ge=6, le=37.5); lon: float | None = Field(None, ge=68, le=98)


@router.patch("/network/vehicles/{vid}")
def vehicle_patch(vid: int, body: VehiclePatch, pk: Pack = Depends(active_pack), p: Principal = Depends(require("planner")), db: Session = Depends(get_db)):
    v = db.get(Vehicle, vid)
    if not v or v.pack_id != pk.id: raise HTTPException(404, "not found")
    for k, val in body.model_dump(exclude_none=True).items(): setattr(v, k, val)
    if body.lat is not None or body.lon is not None: v.position_source, v.last_position_at = "manual", utcnow()
    db.commit(); broker.publish("vehicle.updated", {"id": v.id, "lat": v.lat, "lon": v.lon}); return {"ok": True}


@router.delete("/network/vehicles/{vid}")
def vehicle_del(vid: int, pk: Pack = Depends(active_pack), p: Principal = Depends(require("planner")), db: Session = Depends(get_db)):
    v = db.get(Vehicle, vid)
    if not v or v.pack_id != pk.id: raise HTTPException(404, "not found")
    for s in db.scalars(select(Shipment).where(Shipment.vehicle_id == vid)): s.vehicle_id = None
    db.query(VehiclePosition).filter(VehiclePosition.vehicle_id == vid).delete(); db.delete(v); db.commit(); broker.publish("vehicle.removed", {"id": vid}); return {"ok": True}


class PosIn(BaseModel):
    lat: float = Field(ge=6, le=37.5); lon: float = Field(ge=68, le=98); speed: float = Field(0, ge=0, le=200); heading: float | None = Field(None, ge=0, le=360)


@router.post("/network/vehicles/{vid}/position")
def vehicle_pos(vid: int, body: PosIn, pk: Pack = Depends(active_pack), who: Principal = Depends(device_or_planner), db: Session = Depends(get_db)):
    v = db.get(Vehicle, vid)
    if not v or v.pack_id != pk.id: raise HTTPException(404, "not found")
    if who.device and str(v.device_id or "") != str(who.id): raise HTTPException(403, "device not bound to this vehicle")
    v.lat, v.lon, v.speed, v.position_source, v.last_position_at = body.lat, body.lon, body.speed, "phone" if who.device else "manual", utcnow()
    if body.heading is not None: v.heading = body.heading
    db.add(VehiclePosition(vehicle_id=vid, lat=body.lat, lon=body.lon, speed=body.speed, source=v.position_source)); db.commit()
    broker.publish("vehicle.batch", {"vehicles": [{"id": vid, "lat": body.lat, "lon": body.lon, "heading": v.heading, "speed": body.speed, "status": v.status, "source": v.position_source}]}); return {"ok": True}


@router.post("/network/vehicles/{vid}/device-token")
def device_token(vid: int, pk: Pack = Depends(active_pack), p: Principal = Depends(require("planner")), db: Session = Depends(get_db)):
    v = db.get(Vehicle, vid)
    if not v or v.pack_id != pk.id: raise HTTPException(404, "not found")
    v.device_id = __import__("secrets").token_urlsafe(24); db.commit(); return {"token": make_device_token(v.device_id), "device_id": v.device_id, "track_path": f"/track?vehicle={vid}"}


class LocPatch(BaseModel):
    lat: float | None = Field(None, ge=6, le=37.5); lon: float | None = Field(None, ge=68, le=98); name: str | None = Field(None, max_length=160)


@router.patch("/network/locations/{lid}")
def loc_patch(lid: int, body: LocPatch, request: Request, pk: Pack = Depends(active_pack), p: Principal = Depends(require("planner")), db: Session = Depends(get_db)):
    l = db.get(Location, lid)
    if not l or l.pack_id != pk.id: raise HTTPException(404, "not found")
    if not l.editable: raise HTTPException(403, "location locked")
    old = (l.lat, l.lon, l.name)
    if body.lat is not None and body.lon is not None: l.lat, l.lon = body.lat, body.lon; l.refined_lat = l.refined_lon = None; l.precision = "user-edited"
    if body.name: l.name = body.name
    l.updated_by, l.updated_at = p.id, utcnow()
    for ln in db.scalars(select(Lane).where((Lane.origin_loc_id == lid) | (Lane.dest_loc_id == lid))):
        o, d = db.get(Location, ln.origin_loc_id), db.get(Location, ln.dest_loc_id)
        ln.route_polyline = [[o.lat, o.lon], [d.lat, d.lon]]; ln.route_source = "haversine-approx"
    db.commit(); audit(db, p.id, "location.edit", f"{lid}", request.client.host if request.client else None, {"old": old, "new": [l.lat, l.lon, l.name]})
    broker.publish("node.moved", {"id": lid, "lat": l.lat, "lon": l.lon, "name": l.name}); return {"ok": True}


class LocIn(BaseModel):
    type: str; name: str = Field(min_length=2, max_length=160); lat: float = Field(ge=6, le=37.5); lon: float = Field(ge=68, le=98); city: str | None = Field(None, max_length=64); state: str | None = Field(None, max_length=64)


@router.post("/network/locations")
def loc_add(body: LocIn, request: Request, pk: Pack = Depends(active_pack), p: Principal = Depends(require("planner")), db: Session = Depends(get_db)):
    if body.type not in EDITABLE_TYPES: raise HTTPException(422, "type not allowed")
    l = Location(pack_id=pk.id, code=f"USR-{int(utcnow().timestamp())}", type=body.type, name=body.name, city=body.city, state=body.state, lat=body.lat, lon=body.lon, precision="user-added", confidence="user", editable=True, updated_by=p.id, updated_at=utcnow(), source_metadata={"synthetic": False, "user_added": True})
    db.add(l); db.commit(); audit(db, p.id, "location.add", l.name, request.client.host if request.client else None)
    broker.publish("node.added", {"id": l.id}); return {"id": l.id}


@router.delete("/network/locations/{lid}")
def loc_del(lid: int, pk: Pack = Depends(active_pack), p: Principal = Depends(require("planner")), db: Session = Depends(get_db)):
    l = db.get(Location, lid)
    if not l or l.pack_id != pk.id: raise HTTPException(404, "not found")
    if not (l.source_metadata or {}).get("user_added"): raise HTTPException(409, "only user-added locations can be deleted")
    db.delete(l); db.commit(); broker.publish("node.removed", {"id": lid}); return {"ok": True}


@router.get("/routes")
def get_route(mode: str = Query("road", pattern="^(road|rail|sea|air)$"), o: str = Query(..., pattern=r"^-?\d+(\.\d+)?,-?\d+(\.\d+)?$"), d: str = Query(..., pattern=r"^-?\d+(\.\d+)?,-?\d+(\.\d+)?$"), p: Principal = Depends(require("viewer"))):
    return routing.route(mode, tuple(map(float, o.split(","))), tuple(map(float, d.split(","))))


class Leg(BaseModel):
    mode: str = Field(pattern="^(road|rail|sea|air)$"); o: list[float] = Field(min_length=2, max_length=2); d: list[float] = Field(min_length=2, max_length=2)


@router.post("/routes/multimodal")
def multimodal(legs: list[Leg], p: Principal = Depends(require("viewer"))):
    from services.carbon import lot_carbon
    out = [routing.route(l.mode, tuple(l.o), tuple(l.d)) for l in legs[:6]]
    return {"legs": out, "distance_km": sum(x["distance_km"] for x in out), "duration_s": sum(x["duration_s"] for x in out), "co2e_kg_per_tonne": sum(lot_carbon(x["distance_km"], x["mode"], 1 / 0.002)["co2e_kg"] for x in out)}


@router.get("/geo/geocode")
def geocode(q: str = Query(..., min_length=3, max_length=120), p: Principal = Depends(require("planner")), db: Session = Depends(get_db)):
    from ingest.geocode import geocode as g
    return g(q)


@router.get("/geo/infra")
def infra(kind: str = Query(..., pattern="^[a-z_]{3,16}$"), bbox: str | None = Query(None, pattern=r"^-?\d+(\.\d+)?(,-?\d+(\.\d+)?){3}$"), limit: int = Query(500, le=2000), p: Principal = Depends(require("viewer"))):
    from ingest.infra import features
    return features(kind, bbox, limit)


@router.get("/maps/tiles/{z}/{x}/{y}.png")
def local_tile(z: int, x: int, y: int):
    """Public basemap imagery only; no company records or user-supplied paths."""
    import sqlite3
    from fastapi.responses import Response
    from services.map_tiles import raster_tile, tile_path
    try:
        tile = raster_tile(tile_path(), z, x, y)
    except (sqlite3.Error, OSError):
        raise HTTPException(503, "Local raster MBTiles unavailable") from None
    if not tile:
        raise HTTPException(404, "Local raster tile not installed or outside coverage")
    data, mime = tile
    return Response(data, media_type=mime, headers={"Cache-Control": "public, max-age=3600"})
