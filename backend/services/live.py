"""Live-mode tick: advances simulated vehicles along their lane polyline, updates shipments, publishes batched SSE. Manual/phone positions are never overwritten."""
from __future__ import annotations
import random
from sqlalchemy import select
from database import session_scope
from models.tables import Lane, Pack, Shipment, Vehicle, VehiclePosition, utcnow
from services.events import broker
from services.routing import point_along
import json


def tick(dt_s: float = 5.0, speedup: float = 600.0) -> int:
    moved = []
    with session_scope() as s:
        from services.dataset import active_job
        if active_job(s): return 0
        pk = s.scalar(select(Pack.id).where(Pack.status == "active"))
        if not pk: return 0
        veh = s.scalars(select(Vehicle).where(Vehicle.pack_id == pk, Vehicle.status == "in_transit", Vehicle.position_source == "simulated")).all()
        ships = {x.vehicle_id: x for x in s.scalars(select(Shipment).where(Shipment.pack_id == pk, Shipment.vehicle_id.isnot(None)))}
        lanes = {l.id: l for l in s.scalars(select(Lane).where(Lane.pack_id == pk))}
        for v in veh:
            sh = ships.get(v.id)
            if not sh or not sh.lane_id: continue
            lane = lanes.get(sh.lane_id)
            if lane is None: continue
            coords = (json.loads(lane.route_polyline) if isinstance(lane.route_polyline, str) else lane.route_polyline) or []
            if len(coords) < 2: continue
            pts = [[c[1], c[0]] for c in coords]  # stored lat,lon -> lon,lat
            step = (v.speed or 45.0) * dt_s * speedup / 3600.0 / max(lane.distance_km, 1.0)
            sh.progress = min(1.0, (sh.progress or 0.0) + step)
            lat, lon, hd = point_along(pts, sh.progress)
            v.lat, v.lon, v.heading, v.last_position_at = lat, lon, hd, utcnow(); sh.lat, sh.lon, sh.updated_at = lat, lon, utcnow()
            sh.distance_remaining_km = lane.distance_km * (1 - sh.progress)
            if sh.progress >= 1.0:
                sh.status, v.status = "delivered", "idle"; v.speed = 0.0
            moved.append({"id": v.id, "lat": round(lat, 5), "lon": round(lon, 5), "heading": round(hd, 1), "speed": v.speed, "shipment_id": sh.id, "progress": round(sh.progress, 4), "status": v.status})
            s.add(VehiclePosition(vehicle_id=v.id, lat=lat, lon=lon, speed=v.speed or 0.0, source="simulated"))
    if moved: broker.publish("vehicle.batch", {"vehicles": moved, "pack_id": pk})
    return len(moved)
