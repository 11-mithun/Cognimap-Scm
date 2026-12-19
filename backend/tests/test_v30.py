from pathlib import Path
import pytest
from sqlalchemy import select
from models.tables import Pack, User, WorkItem, Job, ModelRegistry
from services import versions
from services.twin import route_options, simulate


def test_vault_roundtrip_and_recovery(db):
    with db.session_scope() as s:
        p=Pack(name='daimler',seed=42,size='small'); u=User(email='test@local.test',password_hash='hash',role='admin'); s.add_all([p,u]); s.flush(); pid=p.id; uid=u.id
        s.add(WorkItem(pack_id=pid,user_id=uid,kind='note',title='Retain my work',payload={'x':1}))
        s.add(ModelRegistry(pack_id=pid,name='delay',version='original',status='active'))
    versions.begin()
    with db.session_scope() as s:
        s.query(WorkItem).delete(); s.query(ModelRegistry).delete(); s.query(Pack).delete();s.add(Pack(name='bosch',seed=8,size='medium'));s.add(Job(kind='pack.swap',status='running'))
    versions.finish()
    versions.begin()
    versions.restore(versions.directory()/versions.key('daimler','small',42))
    assert versions.current()==('daimler','small',42)
    with db.session_scope() as s:
        assert s.scalar(select(WorkItem)).title=='Retain my work'
        assert s.scalar(select(ModelRegistry)).version=='original'
        assert s.scalar(select(User)).email=='test@local.test'
        assert s.scalar(select(Job)).kind=='pack.swap'
    assert versions.recover()
    assert versions.current()==('bosch','medium',8)
    assert db.integrity_ok()


def test_archive_rollback_preserves_latest_work(db):
    with db.session_scope() as s:s.add(Pack(name='hitachi',seed=9,size='small'))
    versions.begin()
    with db.session_scope() as s:s.scalar(select(Pack)).name='failed'
    assert versions.recover()
    assert versions.current()==('hitachi','small',9)
    assert not versions.recover()


def test_routes_transfer_closed_and_unreachable():
    lanes=[dict(id=1,o=1,d=2,mode='road',distance_km=100,delay_risk=.1),dict(id=2,o=2,d=3,mode='rail',distance_km=100,delay_risk=.1),dict(id=3,o=1,d=3,mode='road',distance_km=500,delay_risk=.9)]
    r=route_options(lanes,1,3,10)
    assert len(r)==5
    cheapest=next(x for x in r if x['name']=='Lowest cost')
    assert [x['id'] for x in cheapest['legs']]==[1,2] and cheapest['transfers']==1
    assert all(x['legs'][0]['id']==3 for x in route_options(lanes,1,3,10,[2]))
    assert not route_options(lanes,3,1,10)
    assert not route_options(lanes,1,3,10,[3])


def test_simulate_tier_propagation_and_no_double_count():
    ss=[dict(id=i,name=str(i),tier=4-i) for i in [1,2,3]]
    ll=[dict(source=1,target=2,share=50),dict(source=2,target=3,share=50),dict(source=3,target=1,share=100)]
    oo=[dict(supplier_id=i,value=100,qty=10) for i in [1,2,3]]
    r=simulate(ss,ll,oo,[1],4,1)
    assert [d['affected'] for d in r['timeline']]==[1,2,3,3]
    assert r['exposure_inr']==175 and r['exposed_units']==17.5
    assert r['suppliers'][-1]['arrival_day']==3
    assert simulate(ss,ll,oo,[1],4,1,20)['exposure_inr']==210


def test_atomic_registry_batch(db):
    from ml.registry import register_many
    with db.session_scope() as s:p=Pack(name='bosch');s.add(p);s.flush();pid=p.id
    def entry(n,v):return dict(name=n,version=v,metrics={},data_hash='h',path='')
    register_many(pid,[entry('delay','a'),entry('failure','a')]);register_many(pid,[entry('delay','b'),entry('failure','b')])
    with db.session_scope() as s:
        assert {r.version for r in s.scalars(select(ModelRegistry).where(ModelRegistry.status=='active'))}=={'b'}
        assert len(s.scalars(select(ModelRegistry).where(ModelRegistry.status=='archived')).all())==2


def test_wilson_interval():
    from ml.evidence import reliability
    a=reliability([1,0],[.5,.5])[0]
    assert 0<a['observed_ci_lower']<.5<a['observed_ci_upper']<1


def test_route_cache_can_upgrade(db, monkeypatch):
    from services import routing
    monkeypatch.setattr(routing.time,'sleep',lambda _:None)
    o,d=(13.,80.),(12.,77.)
    assert routing.route('road',o,d,use_network=False)['approximate']
    class Response:
        def json(self):return {'routes':[{'geometry':{'type':'LineString','coordinates':[[80,13],[77,12]]},'distance':400000,'duration':20000}]}
    monkeypatch.setattr(routing.httpx,'get',lambda *a,**kw:Response())
    r=routing.route('road',o,d,use_network=True)
    assert r['source']=='osrm' and not r['approximate'] and r['distance_km']==400
    assert routing.route('road',o,d,use_network=True)['cached']


def test_reallocation_reserves_committed_capacity(db,monkeypatch):
    import pandas as pd
    from optimiser import sourcing
    from ml import data
    from services.twin import reallocation
    def quote(i,cap,price):
        return sourcing.Candidate(i,str(i),price,price,1,cap,5,80,80,False,0,0,.1,0,0,0,0,0)
    monkeypatch.setattr(sourcing,'candidates',lambda *a:[quote(1,100,10),quote(2,100,8),quote(3,100,12)])
    monkeypatch.setattr(data,'q',lambda *a,**kw:pd.DataFrame([dict(supplier_id=2,committed=90)]))
    r=reallocation(1,1,1,20,30,None,0,1)
    assert r['status']=='optimal'
    assert sum(a['qty'] for a in r['allocation'])==20
    assert all(a['supplier_id']!=1 for a in r['allocation'])
    assert next(a for a in r['allocation'] if a['supplier_id']==2)['qty']==10
    assert r['quote_delta_inr']==0
