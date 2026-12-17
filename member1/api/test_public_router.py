"""实际公共工厂/依赖/错误处理器 + 替身资源；绝不连接 SQL Server。

需要把成员2的 9797052 参考工作树放入 PYTHONPATH，不能用旧独立 app 冒充。
"""
from contextlib import contextmanager
from datetime import date
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

# 公共后端尚在另一功能分支；普通旧分支回归可明确跳过这组可选依赖。
# verify_public_integration.py 固定提供参考工作树，本轮证据 42 项均实际执行。
pytest.importorskip("backend", reason="需提供 9797052 公共后端参考工作树；见成员1公共接入说明")
from backend.app import create_app
from backend.config import ResponseCodes, Settings
from backend.runtime import Runtime
from persistence_python.errors import AccessDenied, AuthenticationError
from persistence_python.permissions import Principal
from member1.api.public_router import get_elder_service, provider
from member1.api.service import ElderService

DATA = dict(elder_name="合成老人", id_card_no="11010119400101001X",
            birth_date="1940-01-01", address="阳光社区-合成住宅", community_name="阳光社区")
ADMIN = Principal(123, "offline-admin", "COMMUNITY_ADMIN")
URL = "/api/m1/elders"


@pytest.fixture(autouse=True)
def no_database(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("公共 Router 离线测试禁止建立数据库连接")
    monkeypatch.setattr("pyodbc.connect", forbidden)
    monkeypatch.setattr("sqlalchemy.create_engine", forbidden)


@pytest.fixture
def harness():
    events = []
    state = SimpleNamespace(actor=ADMIN, commit_error=None, active=False)
    session = object()

    class Database:
        @contextmanager
        def session(self):
            events.append("begin")
            state.active = True
            try:
                yield session
                if state.commit_error:
                    raise state.commit_error
                events.append("commit")
            except Exception:
                events.append("rollback")
                raise
            finally:
                state.active = False
                events.append("close")

        def close(self):
            events.append("dispose")

    class Sessions:
        def resolve(self, received, token):
            assert received is session and state.active
            events.append("resolve")
            if token != "offline-token":
                raise AuthenticationError("不得回显此内部认证错误")
            return state.actor

    service = Mock()
    service.list.return_value = dict(items=[], total=0, page=1, page_size=20)
    service.detail.return_value = dict(elder_id=987, elder_name="合成老人", birth_date=date(1940, 1, 1))
    service.related.return_value = dict(items=[], total=0, page=2, page_size=7)
    service.create.return_value = dict(elder_id=987, archive_status="正常")
    service.update.return_value = dict(elder_id=987, archive_status="注销")
    app = create_app(Settings(profile="test", enabled_modules=("m1",)),
                     runtime_factory=lambda: Runtime(Database(), Sessions()),
                     router_providers=(provider,))
    app.dependency_overrides[get_elder_service] = lambda: service
    with TestClient(app, raise_server_exceptions=False) as client:
        state.app, state.client, state.service = app, client, service
        state.events, state.session = events, session
        state.headers = {"Authorization": "Bearer offline-token"}
        yield state


@pytest.mark.parametrize("method,path,body", [
    ("GET", URL, None), ("GET", URL+"/987", None),
    ("GET", URL+"/987/assessments", None), ("GET", URL+"/987/care-plans", None),
    ("POST", URL, DATA), ("PUT", URL+"/987", {k:v for k,v in DATA.items() if k != "id_card_no"})])
def test_every_operation_requires_real_session(harness, method, path, body):
    h = harness
    response = h.client.request(method, path, json=body,
                                headers={"X-Role": "COMMUNITY_ADMIN", "X-User-ID": "123"})
    assert response.status_code == 401
    assert response.json()["code"] == "AUTHENTICATION_REQUIRED"
    assert not h.events and not h.service.mock_calls


def test_bad_token_rolls_back_without_business_call(harness):
    h = harness
    r = h.client.get(URL, headers={"Authorization": "Bearer invalid-token"})
    assert r.status_code == 401 and "内部" not in r.text
    assert h.events == ["begin", "resolve", "rollback", "close"]
    assert not h.service.mock_calls


def test_combined_page_and_filters_use_one_session_and_server_actor(harness):
    h = harness
    r = h.client.get(URL, headers=h.headers, params=dict(
        page=2, page_size=10, keyword=" 合成 ", status="正常", community_name=" 阳光社区 "))
    assert r.status_code == 200 and r.json()["code"] == "SUCCESS"
    assert h.service.list.call_args.args == (h.session, ADMIN)
    assert h.service.list.call_args.kwargs == dict(page=2, page_size=10, keyword="合成",
                                                  status="正常", community_name="阳光社区")
    assert h.events == ["begin", "resolve", "commit", "close"]


@pytest.mark.parametrize("params", [
    {"page":0}, {"page_size":201}, {"page":"true"}, {"status":"停用"},
    {"keyword":"x"*51}, {"community_name":"x"*51}, {"role":"COMMUNITY_ADMIN"}, {"org_id":1}])
def test_query_validation_has_common_422_and_no_business_call(harness, params):
    h = harness
    r = h.client.get(URL, headers=h.headers, params=params)
    assert r.status_code == 422 and r.json()["code"] == "VALIDATION_ERROR"
    assert "input" not in r.json()["details"]
    assert not h.service.mock_calls and "commit" not in h.events


@pytest.mark.parametrize("suffix", ["0", "-1", "2147483648", "abc"])
def test_positive_sql_int_path_validation(harness, suffix):
    h = harness
    r = h.client.get(URL+"/"+suffix, headers=h.headers)
    assert r.status_code == 422 and not h.service.mock_calls


def test_detail_is_materialized_before_session_close(harness):
    h = harness
    def detail(session, actor, elder_id):
        assert h.active and session is h.session and actor is ADMIN and elder_id == 987
        return dict(elder_id=987, birth_date=date(1940, 1, 1))
    h.service.detail.side_effect = detail
    r = h.client.get(URL+"/987", headers=h.headers)
    assert r.status_code == 200 and r.json()["data"]["birth_date"] == "1940-01-01"
    assert not h.active and h.events[-2:] == ["commit", "close"]


@pytest.mark.parametrize("kind", ["assessments", "care-plans"])
def test_related_parent_scope_remains_service_responsibility(harness, kind):
    h = harness
    r = h.client.get(URL+"/987/"+kind, headers=h.headers, params=dict(page=2,page_size=7))
    assert r.status_code == 200
    h.service.related.assert_called_once_with(h.session, ADMIN, 987, kind, 2, 7)


@pytest.mark.parametrize("path", [URL+"/987", URL+"/987/assessments", URL+"/987/care-plans"])
def test_service_scope_denial_stays_generic_403(harness, path):
    h = harness
    h.service.detail.side_effect = h.service.related.side_effect = AccessDenied("secret record SQL")
    r = h.client.get(path, headers=h.headers)
    assert r.status_code == 403 and r.json()["code"] == "ACCESS_DENIED"
    assert "secret" not in r.text and h.events[-2:] == ["rollback", "close"]


@pytest.mark.parametrize("role", ["SYS_ADMIN", "ORG_MANAGER", "ELDER"])
def test_read_only_or_bound_roles_cannot_write(harness, role):
    h = harness
    h.actor = Principal(9, "offline-reader", role, org_id=2, elder_id=987)
    r = h.client.post(URL, headers=h.headers, json=DATA)
    assert r.status_code == 403 and not h.service.mock_calls
    assert "rollback" in h.events


def test_create_and_edit_keep_strict_schemas_and_share_work_unit(harness):
    h = harness
    r = h.client.post(URL, headers=h.headers, json=DATA)
    assert r.status_code == 201 and r.json()["data"]["archive_status"] == "正常"
    args = h.service.create.call_args.args
    assert args[:2] == (h.session, ADMIN) and args[2].id_card_no == DATA["id_card_no"]
    update = {k:v for k,v in DATA.items() if k != "id_card_no"}
    r = h.client.put(URL+"/987", headers=h.headers, json=update)
    assert r.status_code == 200 and r.json()["data"]["archive_status"] == "注销"
    assert h.service.update.call_args.args[:3] == (h.session, ADMIN, 987)
    assert h.events.count("begin") == h.events.count("resolve") == h.events.count("commit") == 2


@pytest.mark.parametrize("field,value", [("elder_id",1),("archive_status","正常"),("user_id",1),("role","COMMUNITY_ADMIN")])
def test_overposting_identity_or_state_is_rejected(harness, field, value):
    h = harness
    r = h.client.post(URL, headers=h.headers, json={**DATA,field:value})
    assert r.status_code == 422 and not h.service.mock_calls


def test_edit_cannot_change_identity_card(harness):
    h = harness
    r = h.client.put(URL+"/987", headers=h.headers, json=DATA)
    assert r.status_code == 422 and not h.service.mock_calls


def test_flush_integrity_error_is_409_and_rolls_back(harness):
    h = harness
    h.service.create.side_effect = IntegrityError("secret INSERT", {}, Exception("secret duplicate"))
    r = h.client.post(URL, headers=h.headers, json=DATA)
    assert r.status_code == 409 and r.json()["code"] == "CONFLICT"
    assert "secret" not in r.text and h.events[-2:] == ["rollback", "close"]


def test_commit_failure_cannot_send_success(harness):
    h = harness
    # 公共 get_session 的 scope=function 保证退出工作单元后才发送响应。
    # 提交阶段异常在 Router 外，按当前公共兜底映射为 500，不冒称 409 覆盖。
    h.commit_error = IntegrityError("secret COMMIT", {}, Exception("secret"))
    r = h.client.post(URL, headers=h.headers, json=DATA)
    assert r.status_code == 500 and r.json()["code"] == "INTERNAL_ERROR"
    assert "secret" not in r.text and "commit" not in h.events and "rollback" in h.events


def test_sql_program_error_keeps_500_not_dependency_503(harness):
    h = harness
    h.service.list.side_effect = SQLAlchemyError("secret SQL")
    r = h.client.get(URL, headers=h.headers)
    assert r.status_code == 500 and r.json()["code"] == "INTERNAL_ERROR"
    assert "secret" not in r.text and "rollback" in h.events


def test_unavailable_runtime_is_503(harness):
    h = harness
    h.app.state.runtime.initialized = False
    r = h.client.get(URL, headers=h.headers)
    assert r.status_code == 503 and r.json()["code"] == "DEPENDENCY_UNAVAILABLE"
    assert not h.events and not h.service.mock_calls


def test_unsupported_method_keeps_http_405(harness):
    r = harness.client.patch(URL+"/987", headers=harness.headers)
    assert r.status_code == 405 and r.json()["code"] == "VALIDATION_ERROR"


def test_shared_success_code_is_not_hardcoded(harness):
    h = harness
    h.app.state.settings = Settings(profile="test", codes=ResponseCodes(success="TEST_SUCCESS"))
    r = h.client.get(URL, headers=h.headers)
    assert r.json()["code"] == "TEST_SUCCESS"


def test_openapi_has_crud_and_combined_filter_fields(harness):
    paths = harness.client.get("/openapi.json").json()["paths"]
    assert set(paths[URL]) == {"get", "post"}
    assert set(paths[URL+"/{elder_id}"]) == {"get", "put", "delete"}
    assert {p["name"] for p in paths[URL]["get"]["parameters"]} == {
        "page", "page_size", "keyword", "status", "community_name"}
    assert "/api/m1/elders/{elder_id}/assessments" in paths
    assert "/api/m1/elders/{elder_id}/care-plans" in paths


ASSESSMENT = dict(scale_type="ADL", score="88.25", ability_level="轻度失能",
                  assessor_name="合成评估员", assessment_date="2026-12-17", valid_until="2027-12-17")


def test_assessment_writes_pass_scoped_ids_and_strict_data(harness):
    h = harness
    h.service.create_assessment.return_value = h.service.update_assessment.return_value = {"assessment_id": 18}
    h.service.delete_assessment.return_value = {"assessment_id": 18}
    base = URL + "/987/assessments"
    assert h.client.post(base, headers=h.headers, json=ASSESSMENT).status_code == 201
    assert h.client.put(base+"/18", headers=h.headers, json=ASSESSMENT).status_code == 200
    assert h.client.delete(base+"/18", headers=h.headers).status_code == 200
    assert h.service.update_assessment.call_args.args[:4] == (h.session, ADMIN, 987, 18)
    assert h.service.update_assessment.call_args.args[4].model_dump(mode="json") == ASSESSMENT
    h.service.delete_assessment.assert_called_once_with(h.session, ADMIN, 987, 18)
    assert h.events.count("commit") == 3


@pytest.mark.parametrize("invalid", [
    {"elder_id": 1}, {"score":"10000"}, {"score":"12.345"}, {"valid_until":"2026-01-01"},
])
def test_assessment_writes_reject_invalid_values(harness, invalid):
    h = harness
    r = h.client.post(URL+"/987/assessments", headers=h.headers, json={**ASSESSMENT, **invalid})
    assert r.status_code == 422 and not h.service.mock_calls


def test_assessment_write_denied_to_family(harness):
    h = harness
    h.actor = Principal(9, "offline-family", "FAMILY", elder_id=987)
    r = h.client.delete(URL+"/987/assessments/18", headers=h.headers)
    assert r.status_code == 403 and not h.service.mock_calls


def test_assessment_cannot_be_deleted_via_other_parent():
    service = ElderService()
    service.dao = Mock()
    service.dao.assessments.required.return_value = SimpleNamespace(elder_id=2)
    with pytest.raises(AccessDenied):
        service.delete_assessment(object(), ADMIN, elder_id=1, assessment_id=18)
    service.dao.assessments.delete.assert_not_called()


def test_delete_with_dependent_rows_rolls_back(harness):
    h = harness
    h.service.delete.side_effect = IntegrityError("SQL secret", {}, Exception("FK"))
    response = h.client.delete(URL+"/987", headers=h.headers)
    assert response.status_code == 409 and "SQL secret" not in response.text
    assert h.events[-2:] == ["rollback", "close"]
