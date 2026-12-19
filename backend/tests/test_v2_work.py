from fastapi import HTTPException
from sqlalchemy import select
import pytest
from deps import Principal
from models.tables import Pack, User, AuditLog
from routers.work import WorkIn, add_work, list_work, undo_work


def test_private_work_and_audited_undo(db):
    with db.session_scope() as s:
        pack = Pack(name='daimler'); a = User(email='a@local.test', password_hash='test', role='planner'); b = User(email='b@local.test', password_hash='test', role='analyst')
        s.add_all([pack, a, b]); s.flush()
        owner, other = Principal(a.id, a.role), Principal(b.id, b.role)
        item = add_work(WorkIn(kind='task', title='Review sourcing'), pack, owner, s)
        assert list_work(pack, owner, s)[0]['title'] == 'Review sourcing'
        assert list_work(pack, other, s) == []
        with pytest.raises(HTTPException) as err:
            undo_work(item['id'], pack, other, s)
        assert err.value.status_code == 404
        with pytest.raises(HTTPException) as err:
            add_work(WorkIn(kind='task', title='Forbidden'), pack, other, s)
        assert err.value.status_code == 403
        assert undo_work(item['id'], pack, owner, s)['ok']
        assert list_work(pack, owner, s)[0]['status'] == 'cancelled'
        assert len(s.scalars(select(AuditLog)).all()) == 2


def test_bootstrap_creates_local_accounts_once(db, monkeypatch):
    from launch import bootstrap
    with db.session_scope() as s:
        s.add(Pack(name='daimler'))
    bootstrap(); bootstrap()
    with db.session_scope() as s:
        assert len(s.scalars(select(User)).all()) == 4
