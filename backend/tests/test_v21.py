import pytest
from fastapi import HTTPException
from sqlalchemy import select
from deps import Principal
from models.tables import Pack, Part, User
from routers.imports import ImportIn, import_parts, parse_parts
from routers.work import WorkIn, WorkPatch, add_work, update_work

CSV = 'sku,name,category,unit_cost\nNEW-1,"Bolt, steel",fastener,12.5'


@pytest.mark.parametrize('bad', [CSV.replace('12.5', 'nan'), CSV+'\nNEW-1,Other,fastener,1', 'wrong,header\nx,y'])
def test_bad_import(bad):
    with pytest.raises(ValueError):
        parse_parts(bad)


def test_import_preview_commit_duplicate(db):
    with db.session_scope() as s:
        pk = Pack(name='daimler'); u = User(email='admin@test.local', password_hash='x', role='admin')
        s.add_all([pk, u]); s.flush(); p = Principal(u.id, u.role)
        assert import_parts(ImportIn(csv_text=CSV), pk, p, s)['preview'][0]['name'] == 'Bolt, steel'
        assert not list(s.scalars(select(Part)))
        assert import_parts(ImportIn(csv_text=CSV, mode='commit'), pk, p, s)['committed']
        with pytest.raises(HTTPException) as err:
            import_parts(ImportIn(csv_text=CSV, mode='commit'), pk, p, s)
        assert err.value.status_code == 409
        assert len(list(s.scalars(select(Part)))) == 1


def test_work_update_owner_and_terminal(db):
    with db.session_scope() as s:
        pk = Pack(name='daimler'); a = User(email='a@test.local', password_hash='x', role='planner'); b = User(email='b@test.local', password_hash='x', role='planner')
        s.add_all([pk, a, b]); s.flush(); p = Principal(a.id, a.role)
        item = add_work(WorkIn(kind='task', title='Reroute'), pk, p, s)
        with pytest.raises(HTTPException) as err:
            update_work(item['id'], WorkPatch(status='approved'), pk, Principal(b.id,b.role), s)
        assert err.value.status_code == 404
        assert update_work(item['id'], WorkPatch(status='approved'), pk, p, s)['status'] == 'approved'
        update_work(item['id'], WorkPatch(status='cancelled'), pk, p, s)
        with pytest.raises(HTTPException) as err:
            update_work(item['id'], WorkPatch(status='open'), pk, p, s)
        assert err.value.status_code == 409
