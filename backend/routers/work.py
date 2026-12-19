"""Persist reviewable work, isolated to the active pack and signed-in user."""
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from database import get_db
from deps import Principal, active_pack, require
from models.tables import Pack, WorkItem
from services.security import audit
import json

router = APIRouter(prefix='/api/work', tags=['work'])
analyst = require('analyst')


class WorkIn(BaseModel):
    kind: Literal['task', 'decision', 'scenario', 'note']
    title: str = Field(min_length=1, max_length=180)
    status: Literal['open', 'approved', 'rejected', 'snoozed', 'resolved', 'cancelled'] = 'open'
    payload: dict = Field(default_factory=dict)


def serialize(row):
    return {k: getattr(row, k) for k in ('id', 'kind', 'title', 'status', 'payload', 'created_at')}


@router.get('')
def list_work(pk: Pack = Depends(active_pack), p: Principal = Depends(analyst), db: Session = Depends(get_db)):
    return [serialize(r) for r in db.scalars(select(WorkItem).where(WorkItem.pack_id == pk.id, WorkItem.user_id == p.id).order_by(WorkItem.id.desc()).limit(200))]


@router.post('', status_code=201)
def add_work(body: WorkIn, pk: Pack = Depends(active_pack), p: Principal = Depends(analyst), db: Session = Depends(get_db)):
    if (body.kind == 'decision' or body.kind == 'task') and p.role not in ('planner', 'admin'):
        raise HTTPException(403, 'Request planner access to create actions')
    if len(json.dumps(body.payload)) > 16000 or not body.title.strip():
        raise HTTPException(422, 'Invalid work item')
    row = WorkItem(pack_id=pk.id, user_id=p.id, **body.model_dump())
    db.add(row); db.flush()
    audit(db, p.id, 'work.create', str(row.id), detail={'kind': row.kind, 'status': row.status})
    db.commit(); db.refresh(row)
    return serialize(row)


@router.delete('/{item_id}')
def undo_work(item_id: int, pk: Pack = Depends(active_pack), p: Principal = Depends(analyst), db: Session = Depends(get_db)):
    row = db.scalar(select(WorkItem).where(WorkItem.id == item_id, WorkItem.pack_id == pk.id, WorkItem.user_id == p.id))
    if not row:
        raise HTTPException(404, 'Work item not found')
    row.status = 'cancelled'
    audit(db, p.id, 'work.undo', str(row.id))
    db.commit()
    return {'ok': True}


class WorkPatch(BaseModel):
    status: Literal['open', 'approved', 'rejected', 'snoozed', 'resolved', 'cancelled']
    comment: str = Field(default='', max_length=1000)


@router.patch('/{item_id}')
def update_work(item_id: int, body: WorkPatch, pk: Pack = Depends(active_pack), p: Principal = Depends(analyst), db: Session = Depends(get_db)):
    row = db.scalar(select(WorkItem).where(WorkItem.id == item_id, WorkItem.pack_id == pk.id, WorkItem.user_id == p.id))
    if not row:
        raise HTTPException(404, 'Work item not found')
    if row.kind in ('task', 'decision') and p.role not in ('planner', 'admin'):
        raise HTTPException(403, 'Request planner access to update actions')
    if row.status == 'cancelled':
        raise HTTPException(409, 'Cancelled work cannot be changed')
    if body.status in ('approved', 'rejected', 'snoozed') and row.kind not in ('task', 'decision'):
        raise HTTPException(422, 'Only actions can be reviewed')
    previous = row.status
    row.status = body.status
    audit(db, p.id, 'work.update', str(row.id), detail={'previous': previous, 'status': body.status, 'comment': body.comment})
    db.refresh(row)
    return serialize(row)
