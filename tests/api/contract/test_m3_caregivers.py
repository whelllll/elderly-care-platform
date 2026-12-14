"""HTTP contracts using public factory, real M3Service and fake repository/Runtime."""
from types import SimpleNamespace
from unittest.mock import Mock
from fastapi.testclient import TestClient
import pytest
from sqlalchemy.exc import SQLAlchemyError
from backend.app import create_app
from backend.config import Settings
from backend.runtime import Runtime
from backend.registry import RouterProvider
from persistence_python.permissions import Principal
from m3_backend.router import router, get_m3_service
from m3_backend.service import M3Service, BusinessError
from conftest import FakeDatabase, FakeSessions

ROW=dict(caregiver_id=1,caregiver_name='甲',org_id=21,phone='123',service_area='社区',employment_status='在岗',org_name='机构')
AUTH={'Authorization':'Bearer opaque-test-token'}

@pytest.fixture
def m3():
    db=FakeDatabase(); sessions=FakeSessions(db)
    sessions.actor=Principal(7,'manager','ORG_MANAGER',org_id=21)
    repo=Mock(); repo.page.return_value=([ROW],42)
    app=create_app(Settings(profile='test',enabled_modules=('m3',)),runtime_factory=lambda:Runtime(db,sessions),router_providers=(RouterProvider('m3',router,'/m3'),))
    app.dependency_overrides[get_m3_service]=lambda:M3Service(repo)
    sent=[]
    async def observed(scope,receive,send):
        async def capture(message):
            if message['type']=='http.response.start': sent.append((message['status'],list(db.events)))
            await send(message)
        await app(scope,receive,capture)
    with TestClient(observed,raise_server_exceptions=False) as client:
        yield SimpleNamespace(client=client,db=db,sessions=sessions,repo=repo,app=app,sent=sent)
    app.dependency_overrides.clear()

def test_success_and_session(m3):
    r=m3.client.get('/api/m3/caregivers',headers=AUTH)
    assert r.status_code==200
    assert r.json()==dict(code='SUCCESS',message='成功',data=dict(items=[ROW],total=42,page=1,page_size=20))
    assert m3.repo.page.call_args.args[0] is m3.sessions.resolved[0][0]
    assert len(m3.db.session_objects)==len(m3.sessions.resolved)==1
    assert m3.sent==[(200,['open','resolve','commit','close'])]

@pytest.mark.parametrize('query',['page=0','page=true','page_size=201','page_size=0','page=1.5','unknown=x','role_code=SYS_ADMIN','org_id=-1','employment_status=未知'])
def test_invalid(m3,query):
    r=m3.client.get('/api/m3/caregivers?'+query,headers=AUTH)
    assert r.status_code==422 and r.json()['code']=='VALIDATION_ERROR'
    m3.repo.page.assert_not_called()

@pytest.mark.parametrize('headers',[{}, {'Authorization':'Basic abc'},{'Authorization':'Bearer invalid'}])
def test_unauthenticated(m3,headers):
    r=m3.client.get('/api/m3/caregivers',headers=headers)
    assert r.status_code==401 and r.json()['code']=='AUTHENTICATION_REQUIRED'
    m3.repo.page.assert_not_called()

def test_denied(m3):
    m3.sessions.actor=Principal(2,'elder','ELDER',elder_id=1)
    r=m3.client.get('/api/m3/caregivers',headers=AUTH)
    assert r.status_code==403 and r.json()['code']=='ACCESS_DENIED'
    assert m3.db.events[-2:]==['rollback','close']

def test_filters_and_max_page(m3):
    r=m3.client.get('/api/m3/caregivers',headers=AUTH,params=dict(page=2,page_size=200,org_id=21,keyword='甲',service_area='社区',employment_status='在岗'))
    assert r.status_code==200
    query=m3.repo.page.call_args.args[-1]
    assert query.model_dump()==dict(page=2,page_size=200,org_id=21,keyword='甲',service_area='社区',employment_status='在岗')

def test_empty_page_preserves_total(m3):
    m3.repo.page.return_value=([],42)
    assert m3.client.get('/api/m3/caregivers?page=50',headers=AUTH).json()['data']['total']==42

def test_forged_identity(m3):
    m3.client.get('/api/m3/caregivers?org_id=99',headers={**AUTH,'X-Role-Code':'SYS_ADMIN','X-User-Id':'999'})
    assert m3.repo.page.call_args.args[1] is m3.sessions.actor
    assert m3.repo.page.call_args.args[1].org_id==21

@pytest.mark.parametrize('error,status',[(SQLAlchemyError('SECRET SQL'),500),(BusinessError(409,'CUSTOM','SECRET'),409),(ValueError('SECRET'),500)])
def test_error_rollback(m3,error,status):
    m3.repo.page.side_effect=error
    r=m3.client.get('/api/m3/caregivers',headers=AUTH)
    assert r.status_code==status and 'SECRET' not in r.text
    assert m3.db.events[-2:]==['rollback','close']

def test_commit_failure(m3):
    m3.db.commit_fails=True
    r=m3.client.get('/api/m3/caregivers',headers=AUTH)
    assert r.status_code==500 and r.json()['code']=='INTERNAL_ERROR'
    assert 'SECRET' not in r.text
    assert m3.sent[0][0]==500
    assert m3.db.events[-2:]==['rollback','close']

def test_response_validation_failure(m3):
    m3.repo.page.return_value=([{'caregiver_id':'SECRET'}],1)
    r=m3.client.get('/api/m3/caregivers',headers=AUTH)
    assert r.status_code==500 and 'SECRET' not in r.text
    assert m3.db.events[-2:]==['rollback','close']
