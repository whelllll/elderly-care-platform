"""P0.5b：真实 SessionStore + 真实 RBAC 的端到端链路。

替身只有两处，都明确标注：

* ``StubDatabase`` —— 不连接真实 SQL Server；
* ``StubLoginService`` —— 不查询 ``sys_user``。

其余全部是**真实实现**：``SessionStore``（令牌生成/摘要/过期/注销/每请求重读）、
``Principal``、``permissions.require()``、``get_session``/``get_principal``、统一响应与异常。
"""
from contextlib import contextmanager
from dataclasses import replace

import pytest
from fastapi import APIRouter, Depends, Request
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.config import Settings
from backend.dependencies import CurrentPrincipal, RequestSession, get_runtime, require_action
from backend.registry import RouterProvider
from backend.responses import success
from backend.runtime import Runtime
from persistence_python.errors import AuthenticationError
from persistence_python.permissions.types import Principal
from persistence_python.security import SessionStore


class StubSession:
    closed = False


class StubDatabase:
    def __init__(self):
        self.events = []
        self.closed = False

    @contextmanager
    def session(self):
        session = StubSession()
        self.events.append("open")
        try:
            yield session
            self.events.append("commit")
        except Exception:
            self.events.append("rollback")
            raise
        finally:
            session.closed = True
            self.events.append("close")

    def close(self):
        self.closed = True


class StubLoginService:
    """替身：把"查 sys_user"换成内存字典。SessionStore 本身是真的。"""

    def __init__(self, accounts):
        self.accounts = dict(accounts)          # username -> Principal
        self.login_calls = 0

    def login(self, username, password):
        self.login_calls += 1
        principal = self.accounts.get(username)
        if principal is None or password != "correct-password":
            raise AuthenticationError("账号或密码错误，或账号当前不可用。")
        return principal

    def actor_for_user(self, session, user_id):
        for principal in self.accounts.values():
            if principal.user_id == user_id:
                return principal
        raise AuthenticationError("登录会话已失效。")

    def set_principal(self, username, principal):
        self.accounts[username] = principal


COMMUNITY_ADMIN = Principal(101, "comm_admin", "COMMUNITY_ADMIN", org_id=21)
CAREGIVER = Principal(102, "caregiver1", "CAREGIVER", caregiver_id=401)
UNBOUND_ELDER = Principal(103, "elder_nobind", "ELDER")


def _build(ttl=100, max_lifetime=400, clock=None):
    database = StubDatabase()
    login = StubLoginService({
        "comm_admin": COMMUNITY_ADMIN,
        "caregiver1": CAREGIVER,
        "elder_nobind": UNBOUND_ELDER,
    })
    store = SessionStore(login, ttl_seconds=ttl, max_lifetime_seconds=max_lifetime, clock=clock)
    runtime = Runtime(database, store)
    router = APIRouter()

    @router.get("/whoami")
    def whoami(request: Request, session: RequestSession, actor: CurrentPrincipal):
        return success(request, {"user_id": actor.user_id, "role_code": actor.role_code,
                                 "username": actor.username})

    @router.post("/dispatch")
    def dispatch(request: Request, actor=Depends(require_action("order:dispatch"))):
        return success(request, {"allowed": True})

    app = create_app(Settings(profile="test", enabled_modules=("probe",)),
                     runtime_factory=lambda: runtime,
                     router_providers=(RouterProvider("probe", router, "/probe"),))
    app.dependency_overrides[get_runtime] = lambda: runtime
    return app, store, database, login


def _bearer(token):
    return {"Authorization": f"Bearer {token}"}


# ---------------------------------------------------------------- 正常链路
def test_token_from_real_session_store_authenticates_request():
    app, store, database, _ = _build()
    token = store.login("comm_admin", "correct-password")
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/api/probe/whoami", headers=_bearer(token))
    assert response.status_code == 200
    assert response.json() == {"code": "SUCCESS", "message": "成功",
                               "data": {"user_id": 101, "role_code": "COMMUNITY_ADMIN",
                                        "username": "comm_admin"}}
    assert database.events == ["open", "commit", "close"]


def test_principal_comes_from_server_side_session_not_from_headers():
    app, store, _, _ = _build()
    token = store.login("caregiver1", "correct-password")
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/api/probe/whoami", headers={
            **_bearer(token), "X-User-Id": "999", "X-Role-Code": "COMMUNITY_ADMIN",
            "Cookie": "role=COMMUNITY_ADMIN"})
    assert response.json()["data"] == {"user_id": 102, "role_code": "CAREGIVER",
                                       "username": "caregiver1"}


# ---------------------------------------------------------------- 无/坏令牌
@pytest.mark.parametrize("headers", [{}, {"Authorization": "Basic abc"},
                                    {"Authorization": "Bearer "}])
def test_missing_or_malformed_token_is_401_before_any_session(headers):
    app, _, database, _ = _build()
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/api/probe/whoami", headers=headers)
    assert response.status_code == 401
    assert response.json()["code"] == "AUTHENTICATION_REQUIRED"
    assert response.headers["WWW-Authenticate"] == "Bearer"
    # 令牌格式就不合法时，连会话都不该开。
    assert database.events == []


def test_unknown_token_is_401_and_rolls_back():
    # 格式合法但未发放：需要开会话交给 SessionStore.resolve 判定，失败后回滚。
    app, _, database, _ = _build()
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/api/probe/whoami",
                              headers={"Authorization": "Bearer not-issued"})
    assert response.status_code == 401
    assert database.events == ["open", "rollback", "close"]


# ---------------------------------------------------------------- 过期
def test_idle_timeout_invalidates_token():
    now = [0.0]
    app, store, _, _ = _build(ttl=100, clock=lambda: now[0])
    token = store.login("comm_admin", "correct-password")
    now[0] = 99
    with TestClient(app, raise_server_exceptions=False) as client:
        assert client.get("/api/probe/whoami", headers=_bearer(token)).status_code == 200
        now[0] = 250          # 距上次活动 151 秒 > ttl 100
        assert client.get("/api/probe/whoami", headers=_bearer(token)).status_code == 401


def test_absolute_lifetime_expires_even_with_activity():
    now = [0.0]
    app, store, _, _ = _build(ttl=100, max_lifetime=300, clock=lambda: now[0])
    token = store.login("comm_admin", "correct-password")
    with TestClient(app, raise_server_exceptions=False) as client:
        for step in (50, 100, 150, 200, 250):
            now[0] = step
            assert client.get("/api/probe/whoami", headers=_bearer(token)).status_code == 200
        now[0] = 301          # 绝对期限已过，尽管一直在活动
        assert client.get("/api/probe/whoami", headers=_bearer(token)).status_code == 401


# ---------------------------------------------------------------- 注销
def test_logout_invalidates_token_immediately():
    app, store, _, _ = _build()
    token = store.login("comm_admin", "correct-password")
    with TestClient(app, raise_server_exceptions=False) as client:
        assert client.get("/api/probe/whoami", headers=_bearer(token)).status_code == 200
        store.logout(token)
        assert client.get("/api/probe/whoami", headers=_bearer(token)).status_code == 401


def test_logout_is_idempotent_for_unknown_token():
    _, store, _, _ = _build()
    store.logout("never-issued")      # 不抛异常、不泄露该 token 是否存在
    store.logout("never-issued")


# ---------------------------------------------------------------- 账号状态变化
def test_password_change_invalidates_session():
    app, store, _, login = _build()
    token = store.login("comm_admin", "correct-password")
    changed = replace(COMMUNITY_ADMIN, auth_version="hash-after-change")
    login.set_principal("comm_admin", changed)
    with TestClient(app, raise_server_exceptions=False) as client:
        assert client.get("/api/probe/whoami", headers=_bearer(token)).status_code == 401


def test_account_removed_invalidates_session():
    app, store, _, login = _build()
    token = store.login("comm_admin", "correct-password")
    login.accounts.pop("comm_admin")
    with TestClient(app, raise_server_exceptions=False) as client:
        assert client.get("/api/probe/whoami", headers=_bearer(token)).status_code == 401


# ---------------------------------------------------------------- RBAC
def test_rbac_denies_wrong_role_with_real_matrix():
    # order:dispatch 在 roles.py 中只给 COMMUNITY_ADMIN。
    app, store, _, _ = _build()
    token = store.login("caregiver1", "correct-password")
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.post("/api/probe/dispatch", headers=_bearer(token))
    assert response.status_code == 403
    assert response.json()["code"] == "ACCESS_DENIED"


def test_rbac_allows_community_admin():
    app, store, _, _ = _build()
    token = store.login("comm_admin", "correct-password")
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.post("/api/probe/dispatch", headers=_bearer(token))
    assert response.status_code == 200
    assert response.json()["data"] == {"allowed": True}


def test_incomplete_identity_binding_is_403_not_500():
    # require() 会先校验身份绑定：ELDER 缺 elder_id 应 403。
    app, store, _, _ = _build()
    token = store.login("elder_nobind", "correct-password")
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.post("/api/probe/dispatch", headers=_bearer(token))
    assert response.status_code == 403


# ---------------------------------------------------------------- 登录失败
def test_bad_login_credentials_raise_without_leaking_existence():
    _, store, _, _ = _build()
    with pytest.raises(AuthenticationError):
        store.login("comm_admin", "wrong")
    with pytest.raises(AuthenticationError):
        store.login("no-such-user", "wrong")


# ---------------------------------------------------------------- 统一响应
def test_error_envelope_shape_is_stable():
    app, _, _, _ = _build()
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/api/probe/whoami")
    assert set(response.json()) == {"code", "message", "details"}
    assert isinstance(response.json()["code"], str)
    assert response.headers["x-request-id"]


def test_success_envelope_shape_is_stable():
    app, store, _, _ = _build()
    token = store.login("comm_admin", "correct-password")
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/api/probe/whoami", headers=_bearer(token))
    assert set(response.json()) == {"code", "message", "data"}
    assert response.json()["code"] == "SUCCESS"
