from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from deps import active_pack, require
from models.tables import Pack
from ml.data import q
from services.business import records
from services.twin import route_options, simulate_pack
import json

router = APIRouter(prefix='/api')

class RouteRequest(BaseModel):
    origin: int
    destination: int
    weight: float = Field(1, gt=0, le=100000)
    closed: list[int] = Field(default_factory=list,max_length=100)

@router.post('/twin/routes')
def routes(body: RouteRequest, pk: Pack=Depends(active_pack), _=Depends(require('viewer'))):
    lanes = records(q('''select l.id,l.origin_loc_id o,l.dest_loc_id d,l.mode,l.distance_km,l.route_polyline,l.route_source,a.lat olat,a.lon olon,b.lat dlat,b.lon dlon,
        (select max(score) from risk_scores where pack_id=l.pack_id and entity_type='lane' and entity_id=l.id and risk_type='delay') delay_risk
        from lanes l join locations a on a.id=l.origin_loc_id join locations b on b.id=l.dest_loc_id where l.pack_id=:p''',p=pk.id))
    for l in lanes:
        try:
            l['path']=json.loads(l.pop('route_polyline') or 'null')
        except (ValueError, TypeError):
            l['path']=None
    return {'options':route_options(lanes,body.origin,body.destination,body.weight,body.closed),'assumptions':'Directed synthetic lanes; modal speeds and INR/tkm from policy tables; 3h + ₹250/t per transfer; unknown risk uses 0.5 for ranking. Not turn-by-turn navigation.'}

class SimulationRequest(BaseModel):
    supplier_id: int
    days: int = Field(7,ge=1,le=30)
    severity: float = Field(.8,gt=0,le=1)
    demand_pct: float = Field(0,ge=0,le=100)

@router.get('/twin/suppliers')
def suppliers(pk: Pack=Depends(active_pack), _=Depends(require('viewer'))):
    return records(q('select id,name,tier from suppliers where pack_id=:p order by tier,name',p=pk.id))

@router.post('/twin/simulate')
def simulate(body: SimulationRequest,pk: Pack=Depends(active_pack),_=Depends(require('viewer'))):
    try:
        return simulate_pack(pk.id,body.supplier_id,body.days,body.severity,body.demand_pct)
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from exc

class DecisionRequest(BaseModel):
    supplier_id: int
    part_id: int
    quantity: float = Field(gt=0,le=1e7)
    max_lead: float = Field(30,gt=0,le=365)
    max_risk: float | None = Field(None,ge=0,le=1)
    min_local: float = Field(0,ge=0,le=100)
    carbon_weight: float = Field(1,ge=0,le=10)

@router.get('/twin/decision-candidates')
def decision_candidates(pk: Pack=Depends(active_pack), _=Depends(require('viewer'))):
    return records(q('''select o.supplier_id,o.part_id,s.name supplier,p.name part,p.sku,sum(o.qty) quantity,sum(o.qty*o.unit_price) value
        from orders o join suppliers s on s.id=o.supplier_id join parts p on p.id=o.part_id
        where o.pack_id=:p and o.received_at is null group by o.supplier_id,o.part_id order by value desc limit 100''',p=pk.id))

@router.post('/twin/decision')
def decision(body: DecisionRequest, pk: Pack=Depends(active_pack), _=Depends(require('analyst'))):
    from services.twin import reallocation
    try:
        return reallocation(pk.id, **body.model_dump())
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from exc
