from unittest.mock import Mock
from typing import Annotated
from datetime import datetime
import pytest
from persistence_python.permissions import Principal
from m3_backend.operations import OperationsService, OperationsRepository
from m3_backend.router import get_operations_service
from test_m3_caregivers import m3, AUTH, ROW

CERT=dict(certificate_id=1,caregiver_id=1,certificate_no='A',certificate_type='护理',service_id=1,qualification_level='初级',valid_from='2026-01-01',valid_to='2026-12-31',certificate_status='有效',caregiver_name='甲',service_name='护理')
SCHEDULE=dict(schedule_id=1,caregiver_id=1,start_time='2026-12-04T23:00:00',end_time='2026-12-05T01:00:00',max_orders=3,schedule_status='开放',accepted_orders=1,assigned_order_count=2,remaining_capacity=1,has_dispatches=True)
WORK=dict(work_id=1,schedule_id=1,dispatch_id=1,order_id=1,check_in_time='2026-12-04T23:00:00',check_out_time=None,check_in_location='39,116',check_out_location=None,fence_result='通过',review_status='待审核',effective_minutes=None,review_note=None)

@pytest.fixture
def reads(m3):
    repo=Mock(); repo.page.return_value=([SCHEDULE],31); repo.get.return_value=SCHEDULE
    repo.summary.return_value=dict(year=2026,month=12,items=[dict(caregiver_id=1,effective_minutes_total=60,effective_hours_total='1.00',work_month='2026-12-01')])
    m3.app.dependency_overrides[get_operations_service]=lambda:OperationsService(repo)
    m3.ops=repo
    return m3

@pytest.mark.parametrize('path,kind,row',[('/caregivers/1','caregiver',ROW),('/certificates/1','certificate',CERT),('/schedules/1','schedule',SCHEDULE),('/work-records/1','work',WORK)])
def test_details(reads,path,kind,row):
    repo=reads.repo if kind in {'caregiver','certificate'} else reads.ops
    repo.get.return_value=row
    r=reads.client.get('/api/m3'+path,headers=AUTH)
    assert r.status_code==200 and r.json()['code']=='SUCCESS'
    assert repo.get.call_args.args[2:]==(kind,1)
    assert repo.get.call_args.args[0] is reads.sessions.resolved[0][0]
    if kind in {'schedule','work'}:
        key='start_time' if kind=='schedule' else 'check_in_time'
        assert r.json()['data'][key].endswith('+08:00')

@pytest.mark.parametrize('path,repo_name,status',[('/caregivers/1','repo',404),('/certificates/1','repo',404),('/schedules/1','ops',403),('/work-records/1','ops',403)])
def test_missing_preserves_module_policy(reads,path,repo_name,status):
    getattr(reads,repo_name).get.return_value=None
    assert reads.client.get('/api/m3'+path,headers=AUTH).status_code==status
    assert reads.db.events[-2:]==['rollback','close']

@pytest.mark.parametrize('path',['/caregivers/0','/certificates/-1','/schedules/2147483648','/work-records/abc'])
def test_invalid_path(reads,path):
    assert reads.client.get('/api/m3'+path,headers=AUTH).status_code==422

def test_certificates(reads):
    reads.repo.page.return_value=([CERT],1)
    r=reads.client.get('/api/m3/certificates',headers=AUTH,params=dict(caregiver_id=1,service_id=1,certificate_no='A',certificate_status='有效'))
    assert r.status_code==200
    q=reads.repo.page.call_args.args[-1]
    assert q.caregiver_id==1 and q.service_id==1 and q.certificate_status=='有效'

@pytest.mark.parametrize('path,kind',[('/schedules','schedule'),('/work-records','work')])
def test_interval_and_identity_mapping(reads,path,kind):
    reads.ops.page.return_value=([SCHEDULE if kind=='schedule' else WORK],2)
    r=reads.client.get('/api/m3'+path,headers={**AUTH,'X-Role-Code':'SYS_ADMIN'},params=dict(caregiver_id=1,date_from='2026-12-04T15:00:00Z',date_to='2026-12-05T01:00:00+08:00'))
    assert r.status_code==200
    args=reads.ops.page.call_args.args
    assert args[1].org_id==21 and args[-1].start_time==datetime(2026,12,4,23)
    assert r.json()['data']['total']==2

@pytest.mark.parametrize('query',[{'date_from':'2026-12-04T00:00:00'}, {'date_from':'2026-12-04T00:00:00+08:00'}, {'date_from':'2026-12-05T00:00:00+08:00','date_to':'2026-12-04T00:00:00+08:00'}, {'page_size':201}])
def test_invalid_interval(reads,query):
    assert reads.client.get('/api/m3/schedules',headers=AUTH,params=query).status_code==422
    reads.ops.page.assert_not_called()

def test_month_mapping(reads):
    r=reads.client.get('/api/m3/work-statistics/monthly?month=2026-12&caregiver_id=1',headers=AUTH)
    assert r.status_code==200 and r.json()['data']['items'][0]['effective_hours_total']=='1.00'
    q=reads.ops.summary.call_args.args[-1]
    assert (q.year,q.month,q.caregiver_id)==(2026,12,1)

@pytest.mark.parametrize('month',['2026-13','26-12','0000-01','2026-1'])
def test_bad_month(reads,month):
    assert reads.client.get('/api/m3/work-statistics/monthly',headers=AUTH,params={'month':month}).status_code==422

@pytest.mark.parametrize('path',['/certificates','/schedules','/work-records','/work-statistics/monthly?month=2026-12'])
def test_auth_all_reads(reads,path):
    assert reads.client.get('/api/m3'+path).status_code==401
    reads.sessions.actor=Principal(2,'elder','ELDER',elder_id=1)
    assert reads.client.get('/api/m3'+path,headers=AUTH).status_code==403

@pytest.mark.parametrize('path',['/caregivers','/certificates','/schedules','/work-records','/dispatches/1/check-in','/work-records/1/review'])
def test_no_write_routes(reads,path):
    assert reads.client.post('/api/m3'+path,headers=AUTH,json={}).status_code in {404,405}

def test_schedule_count_and_filters_share_scope(monkeypatch):
    from sqlalchemy import Table,Column,Integer,DateTime,String,MetaData,select
    from types import SimpleNamespace
    import persistence_python.models as models
    t=Table('schedule',MetaData(),Column('schedule_id',Integer),Column('caregiver_id',Integer),Column('start_time',DateTime),Column('end_time',DateTime),Column('schedule_status',String))
    c=Table('caregiver',MetaData(),Column('caregiver_id',Integer),Column('org_id',Integer))
    monkeypatch.setattr(models,'Caregiver',SimpleNamespace(caregiver_id=c.c.caregiver_id,org_id=c.c.org_id))
    repo=OperationsRepository(); repo.dao=Mock(return_value=SimpleNamespace(model=SimpleNamespace(__table__=t),_query=lambda a:select(t).where(t.c.caregiver_id==1)))
    from m3_backend.schemas import ScheduleQuery
    session=Mock();session.scalar.return_value=0;session.scalars.return_value=[]
    query=ScheduleQuery(org_id=21,start_time=datetime(2026,12,4),end_time=datetime(2026,12,5))
    repo.page(session,Principal(1,'manager','ORG_MANAGER',org_id=21),'schedule',query)
    count=session.scalar.call_args.args[0]; rows=session.scalars.call_args.args[0]
    assert count.get_final_froms()[0].element.compare(rows.limit(None).offset(None).order_by(None))
    assert 'org_id' in str(rows) and 'end_time >' in str(rows) and 'start_time <' in str(rows)

def test_work_count_uses_same_scoped_interval(monkeypatch):
    from sqlalchemy import Table,Column,Integer,DateTime,MetaData,select
    from types import SimpleNamespace
    import persistence_python.models as models
    from m3_backend.schemas import WorkQuery
    meta=MetaData()
    work=Table('work',meta,Column('work_id',Integer),Column('schedule_id',Integer),Column('check_in_time',DateTime))
    schedule=Table('schedule',meta,Column('schedule_id',Integer),Column('caregiver_id',Integer))
    monkeypatch.setattr(models,'CaregiverSchedule',SimpleNamespace(schedule_id=schedule.c.schedule_id,caregiver_id=schedule.c.caregiver_id))
    repo=OperationsRepository(); repo.dao=Mock(return_value=SimpleNamespace(model=SimpleNamespace(__table__=work),_query=lambda a:select(work).where(work.c.schedule_id==7)))
    session=Mock();session.scalar.return_value=0;session.scalars.return_value=[]
    query=WorkQuery(caregiver_id=1,start_time=datetime(2026,12,4),end_time=datetime(2026,12,5))
    repo.page(session,Principal(1,'manager','ORG_MANAGER',org_id=21),'work',query)
    count=session.scalar.call_args.args[0];rows=session.scalars.call_args.args[0]
    assert count.get_final_froms()[0].element.compare(rows.limit(None).offset(None).order_by(None))
    assert 'check_in_time >=' in str(rows) and 'check_in_time <' in str(rows) and 'caregiver_id' in str(rows)

def test_monthly_caregiver_filter_does_not_replace_scope(monkeypatch):
    from sqlalchemy import select,literal
    import persistence_python.permissions.data_scope as scopes
    from m3_backend.schemas import MonthQuery
    monkeypatch.setattr(scopes,'caregiver_ids',lambda actor:select(literal(7)))
    session=Mock();session.execute.return_value.mappings.return_value=[]
    OperationsRepository().summary(session,Principal(1,'manager','ORG_MANAGER',org_id=21),MonthQuery(year=2026,month=12,caregiver_id=99))
    stmt=session.execute.call_args.args[0]
    assert 'caregiver_id IN' in str(stmt) and 'caregiver_id =' in str(stmt)
    assert 99 in stmt.compile().params.values() and 7 in stmt.compile().params.values()
