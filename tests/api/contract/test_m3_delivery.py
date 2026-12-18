"""Production provider registration, authentication and deployment CORS, without DB."""
import pytest
from fastapi.testclient import TestClient
from backend.app import create_app
from backend.config import Settings
from backend.module_index import available_providers
from backend.runtime import Runtime
from conftest import FakeDatabase, FakeSessions

ENDPOINTS = [
('GET','/caregivers'),('GET','/caregivers/1'),('POST','/caregivers'),('PATCH','/caregivers/1'),
('GET','/certificates'),('GET','/certificates/1'),('POST','/certificates'),('PATCH','/certificates/1'),
('GET','/schedules'),('GET','/schedules/1'),('POST','/schedules'),('PATCH','/schedules/1'),
('GET','/work-records'),('GET','/work-records/1'),('GET','/work-statistics/monthly'),
('POST','/dispatches/1/check-in'),('POST','/dispatches/1/check-out'),('POST','/work-records/1/review')]


def test_server_openapi_has_exactly_18_m3_operations():
    app=create_app(Settings(profile='server',enabled_modules=('common','m1','m2','m3','m5')))
    paths=app.openapi()['paths']
    operations={(method.upper(),path) for path,entry in paths.items() if path.startswith('/api/m3/') for method in entry if method in {'get','post','patch','put','delete'}}
    assert len(operations)==18
    assert available_providers()['m3'].require_auth is True
    for method,path in ENDPOINTS:
        template=next(p for p in paths if p.replace('{caregiver_id}','1').replace('{certificate_id}','1').replace('{schedule_id}','1').replace('{work_id}','1').replace('{dispatch_id}','1')=='/api/m3'+path)
        assert method.lower() in paths[template]


@pytest.mark.parametrize('method,path',ENDPOINTS)
def test_registered_routes_reject_missing_token(method,path):
    db=FakeDatabase()
    app=create_app(Settings(profile='test',enabled_modules=('m3',)),runtime_factory=lambda:Runtime(db,FakeSessions(db)),router_providers=(available_providers()['m3'],))
    with TestClient(app) as client:
        assert client.request(method,'/api/m3'+path,json={} if method in {'POST','PATCH'} else None).status_code==401


def test_patch_preflight_with_documented_deployment_settings():
    db=FakeDatabase()
    app=create_app(Settings(profile='test',enabled_modules=('m3',),cors_origins=('http://127.0.0.1:8090',),cors_allow_methods=('GET','POST','PUT','PATCH','OPTIONS')),runtime_factory=lambda:Runtime(db,FakeSessions(db)),router_providers=(available_providers()['m3'],))
    with TestClient(app) as client:
        r=client.options('/api/m3/caregivers/1',headers={'Origin':'http://127.0.0.1:8090','Access-Control-Request-Method':'PATCH','Access-Control-Request-Headers':'authorization,content-type'})
        assert r.status_code==200
        assert 'PATCH' in r.headers['access-control-allow-methods']
