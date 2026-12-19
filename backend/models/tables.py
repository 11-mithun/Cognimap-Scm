"""SQLAlchemy models mirroring docs/DATA_SPEC.md section 5 and MAP_SPEC section 8."""
from __future__ import annotations
from datetime import datetime, timezone
from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Stamped:
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    source_metadata: Mapped[dict | None] = mapped_column(JSON, default=None)


def pk():
    return mapped_column(Integer, primary_key=True, autoincrement=True)


def pack_fk():
    return mapped_column(Integer, ForeignKey("packs.id", ondelete="CASCADE"), index=True)


def fk(target, **kw):
    return mapped_column(ForeignKey(target), index=True, **kw)


class Pack(Base):
    __tablename__ = "packs"
    id: Mapped[int] = pk()
    name: Mapped[str] = mapped_column(String(64), index=True)
    version: Mapped[str] = mapped_column(String(32), default="1")
    seed: Mapped[int] = mapped_column(Integer, default=0)
    synthetic: Mapped[bool] = mapped_column(Boolean, default=True)
    size: Mapped[str] = mapped_column(String(16), default="small")
    display_name: Mapped[str | None] = mapped_column(String(128))
    sector: Mapped[str | None] = mapped_column(String(64))
    currency: Mapped[str] = mapped_column(String(8), default="INR")
    config: Mapped[dict | None] = mapped_column(JSON)
    loaded_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    status: Mapped[str] = mapped_column(String(16), default="active")  # active|archived|loading|failed


class Location(Stamped, Base):
    __tablename__ = "locations"
    id: Mapped[int] = pk()
    pack_id: Mapped[int] = pack_fk()
    code: Mapped[str | None] = mapped_column(String(32), index=True)
    type: Mapped[str] = mapped_column(String(24), index=True)
    name: Mapped[str] = mapped_column(String(160))
    city: Mapped[str | None] = mapped_column(String(64))
    state: Mapped[str | None] = mapped_column(String(64))
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    refined_lat: Mapped[float | None] = mapped_column(Float)
    refined_lon: Mapped[float | None] = mapped_column(Float)
    needs_review: Mapped[bool] = mapped_column(Boolean, default=False)
    precision: Mapped[str | None] = mapped_column(String(16))
    confidence: Mapped[str | None] = mapped_column(String(16))
    editable: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_by: Mapped[int | None] = mapped_column(Integer)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime)
    capacity: Mapped[float | None] = mapped_column(Float)
    __table_args__ = (Index("ix_loc_pack_type", "pack_id", "type"),)


class Supplier(Stamped, Base):
    __tablename__ = "suppliers"
    id: Mapped[int] = pk()
    pack_id: Mapped[int] = pack_fk()
    name: Mapped[str] = mapped_column(String(160))
    tier: Mapped[int] = mapped_column(Integer, index=True)
    location_id: Mapped[int | None] = fk("locations.id", nullable=True)
    capabilities: Mapped[list | None] = mapped_column(JSON)
    certs: Mapped[list | None] = mapped_column(JSON)
    indigenous_pct: Mapped[float] = mapped_column(Float, default=0.0)
    financial_proxy: Mapped[float] = mapped_column(Float, default=0.5)
    broker_flag: Mapped[bool] = mapped_column(Boolean, default=False)
    category: Mapped[str | None] = mapped_column(String(48))


class SupplierLink(Stamped, Base):
    __tablename__ = "supplier_links"
    id: Mapped[int] = pk()
    pack_id: Mapped[int] = pack_fk()
    from_supplier_id: Mapped[int] = fk("suppliers.id")
    to_supplier_id: Mapped[int] = fk("suppliers.id")
    part_family: Mapped[str | None] = mapped_column(String(48))
    share_pct: Mapped[float] = mapped_column(Float, default=100.0)


class Part(Stamped, Base):
    __tablename__ = "parts"
    id: Mapped[int] = pk()
    pack_id: Mapped[int] = pack_fk()
    sku: Mapped[str] = mapped_column(String(48))
    name: Mapped[str] = mapped_column(String(160))
    category: Mapped[str] = mapped_column(String(48), index=True)
    hs_code: Mapped[str | None] = mapped_column(String(12))
    criticality: Mapped[float] = mapped_column(Float, default=0.5)
    commodity_key: Mapped[str | None] = mapped_column(String(32))
    make_buy: Mapped[str] = mapped_column(String(8), default="buy")
    unit: Mapped[str] = mapped_column(String(8), default="ea")
    unit_cost: Mapped[float] = mapped_column(Float, default=0.0)
    __table_args__ = (UniqueConstraint("pack_id", "sku", name="uq_part_sku"),)


class Bom(Stamped, Base):
    __tablename__ = "bom"
    id: Mapped[int] = pk()
    pack_id: Mapped[int] = pack_fk()
    parent_part_id: Mapped[int] = fk("parts.id")
    child_part_id: Mapped[int] = fk("parts.id")
    qty: Mapped[float] = mapped_column(Float, default=1.0)


class SupplierPart(Stamped, Base):
    __tablename__ = "supplier_parts"
    id: Mapped[int] = pk()
    pack_id: Mapped[int] = pack_fk()
    supplier_id: Mapped[int] = fk("suppliers.id")
    part_id: Mapped[int] = fk("parts.id")
    price: Mapped[float] = mapped_column(Float)
    moq: Mapped[int] = mapped_column(Integer, default=1)
    lead_time_days: Mapped[float] = mapped_column(Float, default=14)
    capacity_per_month: Mapped[float] = mapped_column(Float, default=1000)
    contract_type: Mapped[str] = mapped_column(String(16), default="spot")
    localised_pct: Mapped[float] = mapped_column(Float, default=0.0)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)
    lane_id: Mapped[int | None] = mapped_column(ForeignKey("lanes.id"))


class Lane(Stamped, Base):
    __tablename__ = "lanes"
    id: Mapped[int] = pk()
    pack_id: Mapped[int] = pack_fk()
    origin_loc_id: Mapped[int] = fk("locations.id")
    dest_loc_id: Mapped[int] = fk("locations.id")
    mode: Mapped[str] = mapped_column(String(8))
    distance_km: Mapped[float] = mapped_column(Float)
    route_polyline: Mapped[list | None] = mapped_column(JSON)
    route_source: Mapped[str | None] = mapped_column(String(24))


class Order(Stamped, Base):
    __tablename__ = "orders"
    id: Mapped[int] = pk()
    pack_id: Mapped[int] = pack_fk()
    part_id: Mapped[int] = fk("parts.id")
    supplier_id: Mapped[int] = fk("suppliers.id")
    plant_id: Mapped[int] = mapped_column(ForeignKey("locations.id"))
    lane_id: Mapped[int | None] = mapped_column(ForeignKey("lanes.id"))
    qty: Mapped[float] = mapped_column(Float)
    unit_price: Mapped[float] = mapped_column(Float)
    ordered_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    promised_at: Mapped[datetime] = mapped_column(DateTime)
    received_at: Mapped[datetime | None] = mapped_column(DateTime)
    status: Mapped[str] = mapped_column(String(16), default="open", index=True)
    delay_days: Mapped[float | None] = mapped_column(Float)
    weather_idx: Mapped[float | None] = mapped_column(Float)
    port_congestion: Mapped[float | None] = mapped_column(Float)
    reject_pct: Mapped[float | None] = mapped_column(Float)


class Vehicle(Stamped, Base):
    __tablename__ = "vehicles"
    id: Mapped[int] = pk()
    pack_id: Mapped[int] = pack_fk()
    reg_no: Mapped[str] = mapped_column(String(24))
    type: Mapped[str] = mapped_column(String(16), default="truck")
    driver: Mapped[str | None] = mapped_column(String(64))
    device_id: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16), default="planned")
    icon: Mapped[str] = mapped_column(String(16), default="truck")
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    heading: Mapped[float] = mapped_column(Float, default=0.0)
    speed: Mapped[float] = mapped_column(Float, default=0.0)
    position_source: Mapped[str] = mapped_column(String(12), default="simulated")
    last_position_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    illustrative: Mapped[bool] = mapped_column(Boolean, default=True)


class Route(Stamped, Base):
    __tablename__ = "routes"
    id: Mapped[int] = pk()
    pack_id: Mapped[int | None] = mapped_column(Integer, index=True)
    mode: Mapped[str] = mapped_column(String(8))
    origin: Mapped[str] = mapped_column(String(64))
    dest: Mapped[str] = mapped_column(String(64))
    geometry: Mapped[dict | None] = mapped_column(JSON)
    distance_km: Mapped[float] = mapped_column(Float)
    duration_s: Mapped[float] = mapped_column(Float)
    source: Mapped[str] = mapped_column(String(24))
    approximate: Mapped[bool] = mapped_column(Boolean, default=False)
    hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)


class Shipment(Stamped, Base):
    __tablename__ = "shipments"
    id: Mapped[int] = pk()
    pack_id: Mapped[int] = pack_fk()
    order_id: Mapped[int | None] = fk("orders.id", nullable=True)
    lane_id: Mapped[int | None] = mapped_column(ForeignKey("lanes.id"))
    vehicle_id: Mapped[int | None] = fk("vehicles.id", nullable=True)
    route_id: Mapped[int | None] = mapped_column(ForeignKey("routes.id"))
    origin_loc_id: Mapped[int | None] = mapped_column(ForeignKey("locations.id"))
    dest_loc_id: Mapped[int | None] = mapped_column(ForeignKey("locations.id"))
    status: Mapped[str] = mapped_column(String(16), default="planned", index=True)
    cargo: Mapped[str | None] = mapped_column(String(96))
    quantity: Mapped[float | None] = mapped_column(Float)
    weight_t: Mapped[float | None] = mapped_column(Float)
    priority: Mapped[str] = mapped_column(String(8), default="normal")
    dispatch_at: Mapped[datetime | None] = mapped_column(DateTime)
    eta: Mapped[datetime | None] = mapped_column(DateTime)
    distance_remaining_km: Mapped[float | None] = mapped_column(Float)
    next_checkpoint: Mapped[str | None] = mapped_column(String(96))
    predicted_delay_days: Mapped[float | None] = mapped_column(Float)
    lat: Mapped[float | None] = mapped_column(Float)
    lon: Mapped[float | None] = mapped_column(Float)
    progress: Mapped[float] = mapped_column(Float, default=0.0)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class VehiclePosition(Base):
    __tablename__ = "vehicle_positions"
    id: Mapped[int] = pk()
    vehicle_id: Mapped[int] = mapped_column(ForeignKey("vehicles.id", ondelete="CASCADE"), index=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    speed: Mapped[float] = mapped_column(Float, default=0.0)
    source: Mapped[str] = mapped_column(String(12), default="simulated")


class InventoryLedger(Base):
    __tablename__ = "inventory_ledger"
    id: Mapped[int] = pk()
    pack_id: Mapped[int] = pack_fk()
    part_id: Mapped[int] = fk("parts.id")
    location_id: Mapped[int] = fk("locations.id")
    ts: Mapped[datetime] = mapped_column(DateTime, index=True)
    txn_type: Mapped[str] = mapped_column(String(12))  # receipt|issue|adjust|count
    qty: Mapped[float] = mapped_column(Float)
    system_balance: Mapped[float] = mapped_column(Float)


class InventorySnapshot(Base):
    __tablename__ = "inventory_snapshots"
    id: Mapped[int] = pk()
    pack_id: Mapped[int] = pack_fk()
    part_id: Mapped[int] = fk("parts.id")
    location_id: Mapped[int] = fk("locations.id")
    ts: Mapped[datetime] = mapped_column(DateTime)
    system_qty: Mapped[float] = mapped_column(Float)
    counted_qty: Mapped[float | None] = mapped_column(Float)


class DemandHistory(Base):
    __tablename__ = "demand_history"
    id: Mapped[int] = pk()
    pack_id: Mapped[int] = pack_fk()
    part_id: Mapped[int] = fk("parts.id")
    plant_id: Mapped[int] = mapped_column(ForeignKey("locations.id"))
    date: Mapped[datetime] = mapped_column(DateTime, index=True)
    demand_qty: Mapped[float] = mapped_column(Float)
    order_qty: Mapped[float] = mapped_column(Float)


class PriceHistory(Base):
    __tablename__ = "price_history"
    id: Mapped[int] = pk()
    pack_id: Mapped[int] = pack_fk()
    supplier_part_id: Mapped[int] = fk("supplier_parts.id")
    date: Mapped[datetime] = mapped_column(DateTime, index=True)
    price: Mapped[float] = mapped_column(Float)


class CommoditySeries(Base):
    __tablename__ = "commodity_series"
    id: Mapped[int] = pk()
    key: Mapped[str] = mapped_column(String(32), index=True)
    date: Mapped[datetime] = mapped_column(DateTime, index=True)
    value: Mapped[float] = mapped_column(Float)
    unit: Mapped[str | None] = mapped_column(String(16))
    source: Mapped[str | None] = mapped_column(String(48))
    pack_id: Mapped[int | None] = mapped_column(Integer, index=True)


class MroAsset(Stamped, Base):
    __tablename__ = "mro_assets"
    id: Mapped[int] = pk()
    pack_id: Mapped[int] = pack_fk()
    location_id: Mapped[int] = fk("locations.id")
    name: Mapped[str] = mapped_column(String(96))
    type: Mapped[str] = mapped_column(String(32))
    install_date: Mapped[datetime] = mapped_column(DateTime)
    features: Mapped[dict | None] = mapped_column(JSON)


class MroStock(Stamped, Base):
    __tablename__ = "mro_stock"
    id: Mapped[int] = pk()
    pack_id: Mapped[int] = pack_fk()
    part_id: Mapped[int] = fk("parts.id")
    depot_id: Mapped[int] = fk("locations.id")
    qty: Mapped[float] = mapped_column(Float)
    min_qty: Mapped[float] = mapped_column(Float, default=0)
    criticality: Mapped[float] = mapped_column(Float, default=0.5)
    lead_time_days: Mapped[float] = mapped_column(Float, default=14)
    unit_cost: Mapped[float] = mapped_column(Float, default=0)


class ComplianceRule(Base):
    __tablename__ = "compliance_rules"
    id: Mapped[int] = pk()
    pack_id: Mapped[int | None] = mapped_column(Integer, index=True)
    scheme: Mapped[str] = mapped_column(String(16), index=True)
    clause: Mapped[str] = mapped_column(String(64))
    metric: Mapped[str] = mapped_column(String(48))
    threshold: Mapped[float] = mapped_column(Float)
    source_doc: Mapped[str | None] = mapped_column(String(160))
    version: Mapped[str | None] = mapped_column(String(24))
    as_of: Mapped[str | None] = mapped_column(String(16))
    needs_review: Mapped[bool] = mapped_column(Boolean, default=True)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)


class ContentDeclaration(Stamped, Base):
    __tablename__ = "content_declarations"
    id: Mapped[int] = pk()
    pack_id: Mapped[int] = pack_fk()
    part_id: Mapped[int] = fk("parts.id")
    supplier_id: Mapped[int] = fk("suppliers.id")
    domestic_value_pct: Mapped[float] = mapped_column(Float)
    evidence: Mapped[str | None] = mapped_column(String(96))


class CarbonFactor(Base):
    __tablename__ = "carbon_factors"
    id: Mapped[int] = pk()
    mode: Mapped[str] = mapped_column(String(12), index=True)
    factor_kg_per_tkm: Mapped[float | None] = mapped_column(Float)
    grid_factor: Mapped[float | None] = mapped_column(Float)
    source: Mapped[str | None] = mapped_column(String(160))
    year: Mapped[int | None] = mapped_column(Integer)
    version: Mapped[str | None] = mapped_column(String(16))


class Event(Base):
    __tablename__ = "events"
    id: Mapped[int] = pk()
    pack_id: Mapped[int | None] = mapped_column(Integer, index=True)
    kind: Mapped[str] = mapped_column(String(12), index=True)
    location_id: Mapped[int | None] = mapped_column(ForeignKey("locations.id"))
    lat: Mapped[float | None] = mapped_column(Float)
    lon: Mapped[float | None] = mapped_column(Float)
    severity: Mapped[float] = mapped_column(Float, default=0.0)
    tone: Mapped[float | None] = mapped_column(Float)
    text: Mapped[str | None] = mapped_column(Text)
    ts: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    source_metadata: Mapped[dict | None] = mapped_column(JSON)


class RiskScore(Base):
    __tablename__ = "risk_scores"
    id: Mapped[int] = pk()
    pack_id: Mapped[int] = pack_fk()
    entity_type: Mapped[str] = mapped_column(String(16), index=True)
    entity_id: Mapped[int] = mapped_column(Integer, index=True)
    risk_type: Mapped[str] = mapped_column(String(24), index=True)
    score: Mapped[float] = mapped_column(Float)
    confidence: Mapped[float | None] = mapped_column(Float)
    expected_loss_inr: Mapped[float | None] = mapped_column(Float)
    drivers: Mapped[list | None] = mapped_column(JSON)
    model_version: Mapped[str | None] = mapped_column(String(32))
    ts: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    __table_args__ = (Index("ix_risk_lookup", "pack_id", "entity_type", "entity_id", "risk_type"),)


class AnomalyCase(Base):
    __tablename__ = "anomaly_cases"
    id: Mapped[int] = pk()
    pack_id: Mapped[int] = pack_fk()
    kind: Mapped[str] = mapped_column(String(24), index=True)
    entity_type: Mapped[str] = mapped_column(String(16), default="part")
    entity_id: Mapped[int] = mapped_column(Integer)
    score: Mapped[float] = mapped_column(Float, default=0.0)
    evidence: Mapped[dict | None] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(16), default="open", index=True)
    assignee: Mapped[str | None] = mapped_column(String(64))
    resolution: Mapped[str | None] = mapped_column(Text)
    ts: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Alert(Base):
    __tablename__ = "alerts"
    id: Mapped[int] = pk()
    pack_id: Mapped[int] = pack_fk()
    severity: Mapped[str] = mapped_column(String(10), index=True)
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str | None] = mapped_column(Text)
    entity_type: Mapped[str | None] = mapped_column(String(16))
    entity_id: Mapped[int | None] = mapped_column(Integer)
    impact_inr: Mapped[float | None] = mapped_column(Float)
    suggested_action: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(12), default="open", index=True)
    ts: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)


class ModelRegistry(Base):
    __tablename__ = "model_registry"
    id: Mapped[int] = pk()
    pack_id: Mapped[int | None] = mapped_column(Integer, index=True)
    name: Mapped[str] = mapped_column(String(32), index=True)
    version: Mapped[str] = mapped_column(String(32))
    metrics: Mapped[dict | None] = mapped_column(JSON)
    data_hash: Mapped[str | None] = mapped_column(String(64))
    path: Mapped[str | None] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(12), default="active")
    trained_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = pk()
    email: Mapped[str] = mapped_column(String(160), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(12))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    failed_attempts: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"
    id: Mapped[int] = pk()
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    jti: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    family: Mapped[str] = mapped_column(String(64), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)


class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[int] = pk()
    ts: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    user_id: Mapped[int | None] = mapped_column(Integer)
    action: Mapped[str] = mapped_column(String(48), index=True)
    target: Mapped[str | None] = mapped_column(String(96))
    ip: Mapped[str | None] = mapped_column(String(64))
    detail: Mapped[dict | None] = mapped_column(JSON)


class Dashboard(Base):
    __tablename__ = "dashboards"
    id: Mapped[int] = pk()
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(96))
    layout: Mapped[dict | list | None] = mapped_column(JSON)


class Notification(Base):
    __tablename__ = "notifications"
    id: Mapped[int] = pk()
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    alert_id: Mapped[int] = mapped_column(ForeignKey("alerts.id", ondelete="CASCADE"))
    read_at: Mapped[datetime | None] = mapped_column(DateTime)


class Job(Base):
    __tablename__ = "jobs"
    id: Mapped[int] = pk()
    kind: Mapped[str] = mapped_column(String(32), index=True)
    payload: Mapped[dict | None] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(12), default="queued", index=True)
    progress: Mapped[float] = mapped_column(Float, default=0.0)
    message: Mapped[str | None] = mapped_column(String(200))
    error: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class InfraFeature(Base):
    __tablename__ = "infra_features"
    id: Mapped[int] = pk()
    kind: Mapped[str] = mapped_column(String(16), index=True)
    name: Mapped[str | None] = mapped_column(String(160))
    code: Mapped[str | None] = mapped_column(String(16))
    props: Mapped[dict | None] = mapped_column(JSON)
    geometry: Mapped[dict | None] = mapped_column(JSON)
    minx: Mapped[float] = mapped_column(Float)
    miny: Mapped[float] = mapped_column(Float)
    maxx: Mapped[float] = mapped_column(Float)
    maxy: Mapped[float] = mapped_column(Float)


class GeocodeCache(Base):
    __tablename__ = "geocode_cache"
    id: Mapped[int] = pk()
    key: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    result: Mapped[dict | None] = mapped_column(JSON)
    fetched_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class FeedStatus(Base):
    __tablename__ = "feed_status"
    id: Mapped[int] = pk()
    feed: Mapped[str] = mapped_column(String(24), unique=True)
    ok: Mapped[bool] = mapped_column(Boolean, default=False)
    last_fetch: Mapped[datetime | None] = mapped_column(DateTime)
    detail: Mapped[str | None] = mapped_column(String(200))


class Label(Base):
    """Evaluation-only injected-event labels. Never joined into feature queries."""
    __tablename__ = "labels"
    id: Mapped[int] = pk()
    pack_id: Mapped[int] = pack_fk()
    kind: Mapped[str] = mapped_column(String(24), index=True)
    entity_type: Mapped[str] = mapped_column(String(16))
    entity_id: Mapped[int] = mapped_column(Integer, index=True)
    ts: Mapped[datetime | None] = mapped_column(DateTime)
    detail: Mapped[dict | None] = mapped_column(JSON)


class WorkItem(Base):
    """Pack-scoped action, decision, scenario or note; no external orders are executed."""
    __tablename__ = "work_items"
    id: Mapped[int] = pk()
    pack_id: Mapped[int] = pack_fk()
    user_id: Mapped[int] = fk("users.id")
    kind: Mapped[str] = mapped_column(String(24))
    title: Mapped[str] = mapped_column(String(180))
    status: Mapped[str] = mapped_column(String(24), default="open")
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
