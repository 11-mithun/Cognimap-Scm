"""Bounded CSV part-master imports. Preview and commit use identical validation."""
import csv
import io
import math
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from database import get_db
from deps import Principal, active_pack, require
from models.tables import Pack, Part
from services.security import audit

router = APIRouter(prefix='/api/admin/import', tags=['import'])
admin = require('admin')
COLUMNS = ('sku', 'name', 'category', 'unit_cost')


class ImportIn(BaseModel):
    csv_text: str = Field(min_length=1, max_length=250000)
    mode: Literal['preview', 'commit'] = 'preview'


def parse_parts(text):
    reader = csv.DictReader(io.StringIO(text.lstrip('\ufeff')), strict=True)
    if reader.fieldnames != list(COLUMNS):
        raise ValueError('Expected header: ' + ','.join(COLUMNS))
    rows, seen = [], set()
    for line, raw in enumerate(reader, 2):
        if line > 1001:
            raise ValueError('At most 1000 rows per import')
        if None in raw or any(v is None for v in raw.values()):
            raise ValueError(f'Line {line}: inconsistent columns')
        sku, name, category = (raw[k].strip() for k in COLUMNS[:3])
        if not all(0 < len(v) <= limit for v, limit in [(sku, 48), (name, 160), (category, 48)]):
            raise ValueError(f'Line {line}: missing or overlong text')
        if sku in seen:
            raise ValueError(f'Line {line}: duplicate SKU')
        try:
            cost = float(raw['unit_cost'])
        except ValueError as exc:
            raise ValueError(f'Line {line}: invalid unit cost') from exc
        if not math.isfinite(cost) or not 0 <= cost <= 1e9:
            raise ValueError(f'Line {line}: unit cost outside allowed range')
        seen.add(sku)
        rows.append(dict(sku=sku, name=name, category=category, unit_cost=cost))
    if not rows:
        raise ValueError('No part rows supplied')
    return rows


@router.post('/parts')
def import_parts(body: ImportIn, pk: Pack = Depends(active_pack), p: Principal = Depends(admin), db: Session = Depends(get_db)):
    try:
        rows = parse_parts(body.csv_text)
    except (ValueError, csv.Error) as exc:
        raise HTTPException(422, str(exc)) from exc
    existing = set(db.scalars(select(Part.sku).where(Part.pack_id == pk.id, Part.sku.in_([r['sku'] for r in rows]))))
    if existing:
        raise HTTPException(409, f'{len(existing)} SKUs already exist in the active pack; imports are insert-only')
    if body.mode == 'commit':
        try:
            db.add_all([Part(pack_id=pk.id, **r) for r in rows])
            db.flush()
            audit(db, p.id, 'parts.import', str(pk.id), detail={'count': len(rows)})
        except IntegrityError as exc:
            db.rollback()
            raise HTTPException(409, 'Import conflict; no rows committed') from exc
    return {'count': len(rows), 'preview': rows[:10], 'committed': body.mode == 'commit'}
