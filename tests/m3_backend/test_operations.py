from datetime import datetime
from unittest.mock import Mock
import pytest
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from m3_backend import schemas as s
from m3_backend.service import M3Service, BusinessError, integrity_error
from m3_backend.operations import OperationsService
from persistence_python.permissions import Principal

ACTOR=Principal(1,'manager','ORG_MANAGER',org_id=1)
CG=dict(caregiver_id=1,caregiver_name='甲',org_id=1,phone='123',service_area='社区',employment_status='在岗')
SCHEDULE=dict(schedule_id=1,caregiver_id=1,start_time='2026-12-04T23:00:00',end_time='2026-12-05T01:00:00',max_orders=2,schedule_status='开放',accepted_orders=1,remaining_capacity=1,has_dispatches=False)
WORK=dict(work_id=1,schedule_id=1,dispatch_id=1,order_id=1,check_in_time='2026-12-04T10:00:00',check_out_time='2026-12-04T11:00:00',check_in_location='位置',check_out_location='位置',fence_result='通过',review_status='待审核',effective_minutes=None,review_note=None)

def test_page_composes_filters():
    assert s.CaregiverQuery(keyword='甲',org_id=1).page_size==20
    assert s.CertificateQuery(caregiver_id=1,page_size=200).page_size==200
    assert s.ScheduleQuery(caregiver_id=1,page_size=30).page_size==30

@pytest.mark.parametrize('name', ['😀'*26,'甲'*51])
def test_utf16_overflow(name):
    with pytest.raises(ValidationError): s.CaregiverCreate.model_validate({k:v for k,v in {**CG,'caregiver_name':name}.items() if k!='caregiver_id'})

def test_capacity_boundary():
    assert s.CaregiverCreate.model_validate({k:v for k,v in {**CG,'caregiver_name':'😀'*25,'phone':'1'*20}.items() if k!='caregiver_id'}).caregiver_name=='😀'*25

@pytest.mark.parametrize('message,status',[('UQ_M3_certificate_caregiver_no',409),('FK_M3_caregiver_org_id',422),('CK_M3_work_record_minutes',422),('FK_M3_unknown',500),('secret',500)])
def test_integrity_whitelist(message,status):
    error=integrity_error(IntegrityError('sql',{},Exception(message)))
    assert error.status_code==status
    assert message not in str(error.body)

def test_response_validation_is_server_error():
    repo=Mock();repo.get.return_value={**CG,'org_id':'invalid'}
    with pytest.raises(BusinessError) as e: M3Service(repo).execute(None,ACTOR,'caregiver','get',pk=1)
    assert e.value.status_code==500

def test_programmer_valueerror_not_user_error():
    repo=Mock();repo.get.side_effect=ValueError('bug')
    with pytest.raises(ValueError): M3Service(repo).execute(None,ACTOR,'caregiver','get',pk=1)

@pytest.mark.parametrize('operation', ['get','list','calendar'])
def test_schedule_reads(operation):
    repo=Mock();repo.get.return_value=SCHEDULE;repo.page.return_value=([SCHEDULE],1)
    payload=dict(start_time='2026-12-04T00:00:00',end_time='2026-12-06T00:00:00') if operation=='calendar' else {}
    result=OperationsService(repo).execute(None,ACTOR,'schedule',operation,payload,1)
    assert result['schedule_id']==1 if operation=='get' else result['total']==1

@pytest.mark.parametrize('protected,overlap,code',[(True,False,'SCHEDULE_REFERENCED'),(False,True,'SCHEDULE_OVERLAP')])
def test_schedule_protection(protected,overlap,code):
    repo=Mock();repo.get.return_value={**SCHEDULE,'has_dispatches':protected};repo.overlap.return_value=overlap
    with pytest.raises(BusinessError) as e: OperationsService(repo).execute(None,ACTOR,'schedule','patch',{'max_orders':3},1)
    assert e.value.body['code']==code
    repo.save.assert_not_called()

def test_patch_passes_only_submitted_fields():
    repo=Mock();repo.get.return_value=SCHEDULE;repo.overlap.return_value=False;repo.save.return_value=SCHEDULE
    OperationsService(repo).execute(None,ACTOR,'schedule','patch',{'max_orders':3},1)
    assert repo.save.call_args.args[-2]=={'max_orders':3}

@pytest.mark.parametrize('end',['2026-12-04T23:00:00','2026-12-04T22:00:00'])
def test_invalid_schedule_range(end):
    with pytest.raises(ValidationError): s.ScheduleCreate.model_validate({k:v for k,v in {**SCHEDULE,'end_time':end}.items() if k in s.ScheduleCreate.model_fields})

@pytest.mark.parametrize('protected,minutes,fence,note,status',[(True,30,'通过',None,409),(False,61,'通过',None,422),(False,30,'未通过',None,422)])
def test_review_guards(protected,minutes,fence,note,status):
    repo=Mock();repo.get.return_value={**WORK,'fence_result':fence};repo.protected.return_value=protected
    with pytest.raises(BusinessError) as e: OperationsService(repo).execute(None,ACTOR,'work','review',dict(approved=True,effective_minutes=minutes,note=note),1)
    assert e.value.status_code==status
    repo.action.assert_not_called()

def test_abnormal_review_with_note():
    repo=Mock();repo.get.return_value={**WORK,'fence_result':'未通过'};repo.protected.return_value=False;repo.action.return_value={**WORK,'review_status':'通过','effective_minutes':30}
    assert OperationsService(repo).execute(None,ACTOR,'work','review',dict(approved=True,effective_minutes=30,note='已核实'),1)['effective_minutes']==30

@pytest.mark.parametrize('operation',['check_in','check_out'])
def test_caregiver_action(operation):
    repo=Mock();repo.action.return_value=WORK
    actor=Principal(2,'worker','CAREGIVER',caregiver_id=1)
    result=OperationsService(repo).execute(None,actor,'work',operation,dict(dispatch_id=1,location='39,116'))
    assert result['order_id']==1
    assert repo.action.call_args.args[2]==operation
    repo.action.side_effect=ValueError('duplicate')
    with pytest.raises(BusinessError) as e: OperationsService(repo).execute(None,actor,'work',operation,dict(dispatch_id=1,location='39,116'))
    assert e.value.status_code==409

def test_summary():
    repo=Mock();repo.summary.return_value={'year':2026,'month':12,'items':[]}
    assert OperationsService(repo).execute(None,ACTOR,'work','summary',dict(year=2026,month=12))['items']==[]

@pytest.mark.parametrize('operation',['review','check_in','check_out'])
def test_no_identity(operation):
    repo=Mock()
    with pytest.raises(BusinessError) as e: OperationsService(repo).execute(None,None,'work',operation,{})
    assert e.value.status_code==401
    repo.action.assert_not_called()

def test_half_open_overlap_and_scope():
    from sqlalchemy import Table,Column,Integer,DateTime,String,MetaData,select
    from types import SimpleNamespace
    from m3_backend.operations import OperationsRepository
    t=Table('caregiver_schedule',MetaData(),Column('schedule_id',Integer),Column('caregiver_id',Integer),Column('start_time',DateTime),Column('end_time',DateTime),Column('schedule_status',String))
    repo=OperationsRepository();repo.dao=Mock(return_value=SimpleNamespace(model=SimpleNamespace(__table__=t),_query=lambda actor:select(t).where(t.c.caregiver_id==1)))
    session=Mock();session.scalar.return_value=False
    values=dict(caregiver_id=1,start_time=datetime(2026,12,4,23),end_time=datetime(2026,12,5,1))
    repo.overlap(session,ACTOR,values,2)
    stmt=session.scalar.call_args.args[0]
    assert str(stmt).count('caregiver_id')>=2
    assert 'start_time <' in str(stmt) and 'end_time >' in str(stmt)
    assert 'schedule_id !=' in str(stmt)
    query=s.ScheduleQuery(start_time=values['start_time'],end_time=values['end_time'])
    stmt=repo.statement('schedule',ACTOR,query)
    assert 'start_time <' in str(stmt) and 'end_time >' in str(stmt)


def test_cancelled_schedule_does_not_query_overlap():
    from m3_backend.operations import OperationsRepository
    session=Mock()
    assert OperationsRepository().overlap(session,ACTOR,{'schedule_status':'取消'},None) is False
    session.scalar.assert_not_called()


def test_overlap_excludes_cancelled_existing_rows():
    from sqlalchemy import Table,Column,Integer,DateTime,String,MetaData,select
    from sqlalchemy.dialects import mssql
    from types import SimpleNamespace
    from m3_backend.operations import OperationsRepository
    t=Table('caregiver_schedule',MetaData(),Column('schedule_id',Integer),Column('caregiver_id',Integer),Column('start_time',DateTime),Column('end_time',DateTime),Column('schedule_status',String))
    repo=OperationsRepository()
    repo.dao=Mock(return_value=SimpleNamespace(model=SimpleNamespace(__table__=t),_query=lambda actor:select(t)))
    session=Mock()
    repo.overlap(session,ACTOR,dict(caregiver_id=1,start_time=datetime(2026,12,17,8),end_time=datetime(2026,12,17,9),schedule_status='开放'),None)
    compiled=session.scalar.call_args.args[0].compile(dialect=mssql.dialect())
    assert 'schedule_status !=' in str(compiled)
    assert '取消' in compiled.params.values()
