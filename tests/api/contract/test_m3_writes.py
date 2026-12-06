from unittest.mock import Mock
import pytest
from sqlalchemy.exc import SQLAlchemyError
from persistence_python.errors import AccessDenied
from persistence_python.permissions import Principal
from test_m3_reads import reads, WORK
from test_m3_caregivers import m3, AUTH

CHECKIN='/api/m3/dispatches/1/check-in'
CHECKOUT='/api/m3/dispatches/1/check-out'
REVIEW='/api/m3/work-records/1/review'
DONE={**WORK,'check_out_time':'2026-12-05T00:00:00','check_out_location':'39,116'}

@pytest.fixture
def writes(reads):
    reads.ops.get.return_value=DONE
    reads.ops.protected.return_value=False
    reads.ops.action.return_value=DONE
    return reads

def caregiver(h):
    h.sessions.actor=Principal(8,'worker','CAREGIVER',caregiver_id=1)

@pytest.mark.parametrize('path',[CHECKIN,CHECKOUT])
def test_check_success(writes,path):
    caregiver(writes)
    r=writes.client.post(path,headers=AUTH,json={'location':'39,116'})
    assert r.status_code==200 and r.json()['code']=='SUCCESS'
    assert r.json()['data']['check_in_time'].endswith('+08:00')
    args=writes.ops.action.call_args.args
    assert args[0] is writes.sessions.resolved[0][0]
    assert args[1].caregiver_id==1 and args[3].dispatch_id==1
    assert writes.sent[-1]==(200,['open','resolve','commit','close'])

@pytest.mark.parametrize('approved,payload',[(True,{'effective_minutes':30}),(False,{})])
def test_review_success(writes,approved,payload):
    r=writes.client.post(REVIEW,headers=AUTH,json={'approved':approved,**payload})
    assert r.status_code==200
    req=writes.ops.action.call_args.args[3]
    assert req.approved==approved
    if not approved: assert req.effective_minutes is None

@pytest.mark.parametrize('path,body',[(CHECKIN,{'location':'x'}),(CHECKOUT,{'location':'x'}),(REVIEW,{'approved':False})])
def test_unauthenticated(writes,path,body):
    assert writes.client.post(path,json=body).status_code==401
    writes.ops.action.assert_not_called()

@pytest.mark.parametrize('path,body',[(CHECKIN,{'location':'x'}),(CHECKOUT,{'location':'x'}),(REVIEW,{'approved':False})])
def test_wrong_role(writes,path,body):
    writes.sessions.actor=Principal(3,'elder','ELDER',elder_id=1)
    assert writes.client.post(path,headers=AUTH,json=body).status_code==403
    assert writes.db.events[-2:]==['rollback','close']

@pytest.mark.parametrize('extra',['dispatch_id','user_id','role_code','check_in_time','fence_result'])
def test_no_client_authority(writes,extra):
    caregiver(writes)
    assert writes.client.post(CHECKIN,headers=AUTH,json={'location':'x',extra:1}).status_code==422
    writes.ops.action.assert_not_called()

@pytest.mark.parametrize('location',[None,'',' '*3,'x'*201])
def test_location_contract(writes,location):
    caregiver(writes)
    assert writes.client.post(CHECKIN,headers=AUTH,json={'location':location}).status_code==422

@pytest.mark.parametrize('path',[CHECKIN,CHECKOUT])
def test_duplicate_conflict(writes,path):
    caregiver(writes);writes.ops.action.side_effect=ValueError('SECRET')
    r=writes.client.post(path,headers=AUTH,json={'location':'x'})
    assert r.status_code==409 and r.json()['code']=='CONFLICT' and 'SECRET' not in r.text
    assert writes.db.events[-2:]==['rollback','close']

@pytest.mark.parametrize('path',[CHECKIN,CHECKOUT])
def test_other_caregiver_dispatch_denied(writes,path):
    caregiver(writes);writes.ops.action.side_effect=AccessDenied('SECRET')
    assert writes.client.post(path,headers=AUTH,json={'location':'x'}).status_code==403

def test_cross_org_review(writes):
    writes.ops.get.side_effect=AccessDenied('other org')
    assert writes.client.post(REVIEW,headers=AUTH,json={'approved':False}).status_code==403
    writes.ops.action.assert_not_called()

@pytest.mark.parametrize('status,end',[('通过',DONE['check_out_time']),('驳回',DONE['check_out_time']),('待审核',None)])
def test_review_gate(writes,status,end):
    writes.ops.get.return_value={**DONE,'review_status':status,'check_out_time':end}
    assert writes.client.post(REVIEW,headers=AUTH,json={'approved':False}).status_code==409
    writes.ops.action.assert_not_called()

@pytest.mark.parametrize('minutes',[True,'30',1.5,-1,61])
def test_invalid_minutes(writes,minutes):
    assert writes.client.post(REVIEW,headers=AUTH,json={'approved':True,'effective_minutes':minutes}).status_code==422
    writes.ops.action.assert_not_called()

def test_rejected_minutes_forbidden(writes):
    assert writes.client.post(REVIEW,headers=AUTH,json={'approved':False,'effective_minutes':1}).status_code==422

def test_protected_work(writes):
    writes.ops.protected.return_value=True
    assert writes.client.post(REVIEW,headers=AUTH,json={'approved':False}).status_code==409
    writes.ops.action.assert_not_called()

def test_fence_note(writes):
    writes.ops.get.return_value={**DONE,'fence_result':'未通过'}
    assert writes.client.post(REVIEW,headers=AUTH,json={'approved':True,'effective_minutes':30}).status_code==422
    assert writes.client.post(REVIEW,headers=AUTH,json={'approved':True,'effective_minutes':30,'note':'核实说明'}).status_code==200

@pytest.mark.parametrize('path', [CHECKIN,CHECKOUT,REVIEW])
def test_commit_failure(writes,path):
    if path!=REVIEW: caregiver(writes)
    writes.db.commit_fails=True
    r=writes.client.post(path,headers=AUTH,json={'approved':False} if path==REVIEW else {'location':'x'})
    assert r.status_code==500 and 'SECRET' not in r.text
    assert writes.sent[-1][0]==500 and writes.db.events[-2:]==['rollback','close']

def test_sql_error_safe(writes):
    caregiver(writes);writes.ops.action.side_effect=SQLAlchemyError('SECRET SQL')
    r=writes.client.post(CHECKIN,headers=AUTH,json={'location':'x'})
    assert r.status_code==500 and 'SECRET' not in r.text
    assert writes.db.events[-2:]==['rollback','close']
