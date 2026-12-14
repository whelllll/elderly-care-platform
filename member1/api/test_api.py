"""HTTP契约与事务适配器离线测试：不创建数据库，不模拟SQL Server通过。"""
from contextlib import contextmanager
from datetime import date
from unittest.mock import Mock
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError
from persistence_python.errors import AccessDenied, AuthenticationError
from persistence_python.permissions import Principal, require
from member1.api.app import create_app
from member1.api.service import ElderService
from member1.api.integration import make_context

DATA=dict(elder_name="合成老人",id_card_no="11010119400101001X",birth_date="1940-01-01",address="阳光社区-测试住宅",community_name="阳光社区")


@pytest.fixture(autouse=True)
def no_database(monkeypatch):
    def forbidden(*a, **k):
        pytest.fail("离线测试禁止连接数据库")
    monkeypatch.setattr("pyodbc.connect", forbidden)
    monkeypatch.setattr("sqlalchemy.create_engine", forbidden)


def fixture_client(service=None, actor=None, commit_error=None):
    events=[]
    @contextmanager
    def context(request):
        events.append("begin")
        try:
            if actor is None:
                raise AuthenticationError("需要服务端身份")
            yield type("Context", (), {"session": object(), "actor": actor})()
            if commit_error:
                raise commit_error
            events.append("commit")
        except Exception:
            events.append("rollback")
            raise
    return TestClient(create_app(context, service or Mock())), events


def test_default_application_fails_closed():
    response=TestClient(create_app()).get("/api/m1/elders")
    assert response.status_code==503
    assert response.json()["code"]=="M1_NOT_CONFIGURED"


def test_openapi_documents_all_operations():
    spec=TestClient(create_app()).get("/openapi.json").json()
    assert {"get","post"} <= spec["paths"]["/api/m1/elders"].keys()
    assert {"get","put"} <= spec["paths"]["/api/m1/elders/{elder_id}"].keys()


@pytest.mark.parametrize("query",["page=0","page_size=201","status=删除","keyword="+"a"*51])
def test_invalid_query_rejected_before_session(query):
    client,events=fixture_client(actor=object())
    assert client.get("/api/m1/elders?"+query).status_code==422
    assert not events


def test_no_client_role_or_id_can_authorize_request():
    client,events=fixture_client()
    response=client.get("/api/m1/elders",headers={"X-Role":"COMMUNITY_ADMIN","X-User-ID":"1"})
    assert response.status_code==401 and events==["begin","rollback"]


def test_list_contract_and_filters():
    service=Mock();service.list.return_value={"items":[],"total":0,"page":2,"page_size":10}
    actor=object();client,events=fixture_client(service,actor)
    response=client.get("/api/m1/elders?page=2&page_size=10&keyword= 合成 &status=正常")
    assert response.status_code==200 and response.json()["data"]["total"]==0
    assert response.json()["code"]=="SUCCESS" and "message" in response.json()
    assert service.list.call_args.kwargs["keyword"]=="合成"
    assert events==["begin","commit"]


def test_list_pagination_and_all_business_filters_can_coexist():
    """防止后续只用PageParams校验整份query而误拒合法业务筛选。"""
    service=Mock();service.list.return_value={"items":[],"total":0,"page":3,"page_size":12}
    actor=object();client,events=fixture_client(service,actor)
    response=client.get("/api/m1/elders",params={
        "page":3,"page_size":12,"keyword":" 合成老人 ","status":"正常","community_name":" 阳光社区 "})
    assert response.status_code==200
    assert response.json()=={"code":"SUCCESS","message":"成功","data":{"items":[],"total":0,"page":3,"page_size":12}}
    assert service.list.call_args.args[1] is actor
    assert service.list.call_args.kwargs==dict(page=3,page_size=12,keyword="合成老人",status="正常",community_name="阳光社区")
    assert events==["begin","commit"]


def test_business_filters_can_use_default_pagination():
    service=Mock();service.list.return_value={"items":[],"total":0,"page":1,"page_size":20}
    client,events=fixture_client(service,object())
    response=client.get("/api/m1/elders",params={"status":"迁出","community_name":"阳光社区"})
    assert response.status_code==200
    assert service.list.call_args.kwargs==dict(page=1,page_size=20,keyword="",status="迁出",community_name="阳光社区")
    assert events==["begin","commit"]


@pytest.mark.parametrize("invalid",[
    {"page":0},{"page_size":201},{"status":"停用"},
    {"keyword":"a"*51},{"community_name":"a"*51}])
def test_invalid_field_among_combined_filters_rejected_before_work_unit(invalid):
    service=Mock();client,events=fixture_client(service,object())
    params={"page":2,"page_size":10,"keyword":"合成","status":"正常","community_name":"阳光社区",**invalid}
    response=client.get("/api/m1/elders",params=params)
    assert response.status_code==422
    assert response.json()["code"]=="VALIDATION_ERROR"
    assert not events
    service.list.assert_not_called()


@pytest.mark.parametrize("kind",["assessments","care-plans"])
def test_related_lists_keep_pagination_contract(kind):
    service=Mock();service.related.return_value={"items":[],"total":0,"page":2,"page_size":7}
    actor=object();client,events=fixture_client(service,actor)
    response=client.get(f"/api/m1/elders/23/{kind}",params={"page":2,"page_size":7})
    assert response.status_code==200
    assert service.related.call_args.args[1:]==(actor,23,kind,2,7)
    assert response.json()["data"]["page_size"]==7
    assert events==["begin","commit"]


def test_openapi_exposes_pagination_and_all_elder_filters_as_query_fields():
    spec=TestClient(create_app()).get("/openapi.json").json()
    fields=spec["paths"]["/api/m1/elders"]["get"]["parameters"]
    assert len(fields)==5
    assert {field["name"] for field in fields}=={"page","page_size","keyword","status","community_name"}
    assert all(field["in"]=="query" for field in fields)


@pytest.mark.parametrize("path",["/api/m1/elders/20","/api/m1/elders/20/assessments","/api/m1/elders/20/care-plans"])
def test_scoped_service_denial_not_existence_leak(path):
    service=Mock();service.detail.side_effect=AccessDenied("记录不存在或不在当前数据范围")
    service.related.side_effect=AccessDenied("记录不存在或不在当前数据范围")
    client,events=fixture_client(service,object())
    assert client.get(path).status_code==403 and events[-1]=="rollback"


def test_create_and_update_are_validated_and_commit():
    service=Mock();service.create.return_value={"elder_id":7};service.update.return_value={"elder_id":7}
    client,events=fixture_client(service,object())
    assert client.post("/api/m1/elders",json=DATA).status_code==201
    body={k:v for k,v in DATA.items() if k!="id_card_no"}
    assert client.put("/api/m1/elders/7",json=body).status_code==200
    assert events==["begin","commit","begin","commit"]


def test_old_unprefixed_path_is_not_registered():
    response=TestClient(create_app()).get("/api/elders")
    assert response.status_code==404
    assert set(response.json())=={"code","message","details"}


@pytest.mark.parametrize("extra",[{"elder_id":1},{"archive_status":"注销"},{"user_id":1},{"role_code":"COMMUNITY_ADMIN"},{"birth_date":"2999-01-01"},{"elder_name":"  "}])
def test_create_rejects_overposting_and_invalid_fields(extra):
    client,events=fixture_client(actor=object())
    response=client.post("/api/m1/elders",json={**DATA,**extra})
    assert response.status_code==422 and not events
    assert DATA["id_card_no"] not in response.text


def test_update_cannot_change_id_card():
    client,events=fixture_client(actor=object())
    assert client.put("/api/m1/elders/1",json=DATA).status_code==422
    assert not events


def test_commit_failure_does_not_return_success_or_sql():
    service=Mock();service.create.return_value={"elder_id":9}
    client,events=fixture_client(service,object(),IntegrityError("SECRET SQL",{},Exception("secret")))
    response=client.post("/api/m1/elders",json=DATA)
    assert response.status_code==409 and "SECRET" not in response.text
    assert events==["begin","rollback"]


def test_real_dao_permissions_used_for_writes():
    actor=Principal(user_id=1,username="admin",role_code="SYS_ADMIN")
    with pytest.raises(AccessDenied):
        ElderService().dao.elders._writable(actor)
    require(Principal(user_id=2,username="community",role_code="COMMUNITY_ADMIN"),"elder_profile:write")


@pytest.mark.parametrize("name",["Codex_M1M5_Data_123", "master"])
def test_adapter_refuses_non_test_database_without_connecting(name):
    with pytest.raises(ValueError):
        make_context(Mock(), Mock(), expected_database=name)


def test_adapter_write_requires_explicit_authorization_before_database():
    db=Mock(); service=Mock()
    client=TestClient(create_app(make_context(db,Mock(),expected_database="M1_Integration_Test_Offline"), service))
    assert client.post("/api/m1/elders",json=DATA,headers={"Authorization":"Bearer session-token"}).status_code==403
    db.session.assert_not_called()
    service.create.assert_not_called()


@pytest.mark.parametrize("actual,status",[("M1_Integration_Test_Offline",200),("Codex_Data",503)])
def test_adapter_checks_actual_database_and_resolves_server_identity(actual,status):
    actor=object(); session=Mock(); session.scalar.return_value=actual
    db=Mock();sessions=Mock();sessions.resolve.return_value=actor
    @contextmanager
    def work():
        yield session
    db.session=work
    service=Mock();service.list.return_value={"items":[],"total":0,"page":1,"page_size":20}
    client=TestClient(create_app(make_context(db,sessions,expected_database="M1_Integration_Test_Offline"), service))
    response=client.get("/api/m1/elders",headers={"Authorization":"Bearer session-token"})
    assert response.status_code==status
    if status==200:
        sessions.resolve.assert_called_once_with(session,"session-token")
        assert service.list.call_args.args[1] is actor
    else:
        sessions.resolve.assert_not_called()
