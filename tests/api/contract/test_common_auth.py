"""公共认证接口：login / logout / me。

**验证边界（务必先读）**
--------------------
``LoginService`` 内部的锁定与失败计数逻辑运行在真实 ``sys_user`` 上（行锁、
``login_fail_count``、``lock_until``），没有数据库就无法执行。本文件因此：

* **真实**：``SessionStore``（令牌签发/解析/注销）、``require()`` 与动作词表、
  ``Principal``、路由、统一响应与错误码；
* **替身**：``StubLoginService`` 代替"查 sys_user + 校验 PBKDF2"这一步。

所以这里证明的是**HTTP 层契约与 Session 集成**,不是"真实账号能登录"。
真实登录、账号锁定、失败计数必须等测试库验证。
"""
import logging
from contextlib import contextmanager
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.config import Settings
from backend.dependencies import get_runtime
from backend.module_index import available_providers
from backend.modules.common import ALL_ACTIONS, all_actions, permissions_of
from backend.runtime import Runtime
from persistence_python.errors import AuthenticationError
from persistence_python.permissions.types import Principal
from persistence_python.security import SessionStore

FAILED_MESSAGE = "账号或密码错误，或账号当前不可用。"


class StubSession:
    closed = False

    def __init__(self, real_names=None):
        self.real_names = real_names or {}

    def scalar(self, statement, params=None):
        # /me 的 real_name 查询：只按服务端 actor.user_id 取一列。
        # 返回 None 表示"按该 user_id 查不到行"，不是数据库存储 NULL。
        return self.real_names.get((params or {}).get("uid"))


class StubDatabase:
    def __init__(self, real_names=None):
        self.closed = False
        self.sessions = 0
        self.real_names = real_names or {}

    @contextmanager
    def session(self):
        self.sessions += 1
        yield StubSession(self.real_names)

    def close(self):
        self.closed = True


class StubLoginService:
    """替身：把"查 sys_user + PBKDF2 校验"换成内存记录。

    ``status`` 取 ``正常``/``停用``/``锁定``;连续 5 次失败转 ``锁定``——
    这只是模拟 LoginService 的对外行为，用于验证 HTTP 层表现，
    **不代表**真实锁定规则已被验证。
    """

    def __init__(self, accounts):
        self.accounts = accounts           # username -> dict
        self.login_calls = 0

    def login(self, username, password):
        self.login_calls += 1
        record = self.accounts.get(username)
        if record is None:
            # 真实实现会走 dummy hash 做等长校验；此处只需同样的"拒绝"结果。
            raise AuthenticationError(FAILED_MESSAGE)
        if record["status"] != "正常":
            raise AuthenticationError(FAILED_MESSAGE)
        if record["password"] != password:
            record["fails"] += 1
            if record["fails"] >= 5:
                record["status"] = "锁定"
            raise AuthenticationError(FAILED_MESSAGE)
        record["fails"] = 0
        return record["principal"]

    def actor_for_user(self, session, user_id):
        for record in self.accounts.values():
            if record["principal"].user_id == user_id:
                return record["principal"]
        raise AuthenticationError("登录会话已失效。")


COMMUNITY_ADMIN = Principal(101, "comm_admin", "COMMUNITY_ADMIN", org_id=21, audit_org="阳光社区")
CAREGIVER = Principal(102, "caregiver1", "CAREGIVER", caregiver_id=401)

ACCOUNTS = {
    "comm_admin": {"password": "AdminPass123", "principal": COMMUNITY_ADMIN,
                   "status": "正常", "fails": 0},
    "caregiver1": {"password": "CarePass123", "principal": CAREGIVER,
                   "status": "正常", "fails": 0},
    "disabled": {"password": "Disabled123", "principal": Principal(103, "disabled", "ELDER", elder_id=301),
                 "status": "停用", "fails": 0},
    "locked": {"password": "Locked123", "principal": Principal(104, "locked", "ELDER", elder_id=302),
               "status": "锁定", "fails": 5},
}


def _build(*, ttl=1800, clock=None):
    # 101=张秀兰；102 的 None 表示"按 user_id 查不到行"（API 允许 None），
    # 不是数据库存储 NULL——sys_user.real_name 在 DDL 中是 NOT NULL。
    database = StubDatabase({101: "张秀兰", 102: None})
    login_service = StubLoginService({name: dict(record) for name, record in ACCOUNTS.items()})
    store = SessionStore(login_service, ttl_seconds=ttl, max_lifetime_seconds=28800, clock=clock)
    runtime = Runtime(database, store)
    provider = available_providers()["common"]
    app = create_app(Settings(profile="test", enabled_modules=("common",)),
                     runtime_factory=lambda: runtime,
                     router_providers=(provider,))
    app.dependency_overrides[get_runtime] = lambda: runtime
    return app, store, login_service


def _client(app):
    return TestClient(app, raise_server_exceptions=False)


def _bearer(token):
    return {"Authorization": f"Bearer {token}"}


# ---------------------------------------------------------------- login 成功
def test_login_with_correct_credentials_returns_opaque_token():
    app, _, _ = _build()
    with _client(app) as client:
        response = client.post("/api/common/login",
                               json={"username": "comm_admin", "password": "AdminPass123"})
    assert response.status_code == 200
    body = response.json()
    assert body["code"] == "SUCCESS"
    assert set(body["data"]) == {"token", "token_type", "expires_in"}
    assert body["data"]["token_type"] == "Bearer"
    assert body["data"]["expires_in"] == 1800
    assert len(body["data"]["token"]) >= 32
    # 令牌必须是不透明串，不能是 JWT（三段式）。
    assert body["data"]["token"].count(".") == 0


def test_login_response_is_not_cached():
    app, _, _ = _build()
    with _client(app) as client:
        response = client.post("/api/common/login",
                               json={"username": "comm_admin", "password": "AdminPass123"})
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["Pragma"] == "no-cache"


def test_login_response_never_leaks_credentials_or_internal_fields():
    app, _, _ = _build()
    with _client(app) as client:
        response = client.post("/api/common/login",
                               json={"username": "comm_admin", "password": "AdminPass123"})
    for leaked in ("AdminPass123", "password", "salt", "hash", "auth_version", "PBKDF2"):
        assert leaked not in response.text


def test_issued_token_can_access_protected_endpoint():
    app, _, _ = _build()
    with _client(app) as client:
        token = client.post("/api/common/login",
                            json={"username": "comm_admin", "password": "AdminPass123"}).json()["data"]["token"]
        response = client.get("/api/common/me", headers=_bearer(token))
    assert response.status_code == 200
    assert response.json()["data"]["user_id"] == 101


def test_login_does_not_require_bearer_token():
    app, _, _ = _build()
    with _client(app) as client:
        # 完全不带头
        assert client.post("/api/common/login",
                           json={"username": "comm_admin", "password": "AdminPass123"}).status_code == 200
        # 带一个无关的坏头也不影响（登录本就不校验传入令牌）
        assert client.post("/api/common/login",
                           json={"username": "comm_admin", "password": "AdminPass123"},
                           headers={"Authorization": "Bearer garbage"}).status_code == 200


# ---------------------------------------------------------------- login 失败
@pytest.mark.parametrize("username,password", [
    ("comm_admin", "WrongPass123"),      # 密码错
    ("ghost_user", "Whatever123"),       # 账号不存在
    ("disabled", "Disabled123"),         # 停用
    ("locked", "Locked123"),             # 锁定
])
def test_login_failures_share_one_message(username, password):
    app, _, _ = _build()
    with _client(app) as client:
        response = client.post("/api/common/login",
                               json={"username": username, "password": password})
    assert response.status_code == 401
    body = response.json()
    assert body["code"] == "AUTHENTICATION_REQUIRED"
    assert body["message"] == FAILED_MESSAGE
    assert response.headers.get("Cache-Control") == "no-store"
    assert response.headers.get("Pragma") == "no-cache"
    assert "token" not in body.get("data", {})
    # 不得出现"用户不存在/停用/锁定"这类可枚举差异。
    for distinguishing in ("不存在", "停用", "锁定", "禁用"):
        assert distinguishing not in response.text


def test_repeated_wrong_password_stays_uniform_and_finally_locks():
    app, _, login_service = _build()
    with _client(app) as client:
        statuses = []
        for _ in range(5):
            statuses.append(client.post("/api/common/login",
                                        json={"username": "caregiver1",
                                              "password": "WrongPass123"}).status_code)
        # 第 6 次即使密码正确也应为 401（账号已被锁定）
        after_lock = client.post("/api/common/login",
                                 json={"username": "caregiver1", "password": "CarePass123"})
    assert statuses == [401] * 5
    assert after_lock.status_code == 401
    assert after_lock.json()["message"] == FAILED_MESSAGE
    assert login_service.accounts["caregiver1"]["status"] == "锁定"


def test_success_resets_failure_counter():
    app, _, login_service = _build()
    with _client(app) as client:
        for _ in range(3):
            client.post("/api/common/login", json={"username": "caregiver1", "password": "WrongPass123"})
        assert login_service.accounts["caregiver1"]["fails"] == 3
        ok = client.post("/api/common/login", json={"username": "caregiver1", "password": "CarePass123"})
    assert ok.status_code == 200
    assert login_service.accounts["caregiver1"]["fails"] == 0


@pytest.mark.parametrize("payload", [
    {}, {"username": "comm_admin"}, {"password": "x"},
    {"username": "", "password": "x"},
    {"username": "  ", "password": "x"},
    {"username": "a" * 51, "password": "x"},
    {"username": "comm_admin", "password": "x" * 129},
    {"username": "comm_admin", "password": "x", "role_code": "SYS_ADMIN"},
])
def test_login_body_validation(payload):
    app, _, _ = _build()
    with _client(app) as client:
        response = client.post("/api/common/login", json=payload)
    assert response.status_code == 422
    assert response.json()["code"] == "VALIDATION_ERROR"
    assert set(response.json()["details"]) == {"error_count"}


def test_username_is_stripped_but_password_is_not():
    app, login_store, _ = _build()
    with _client(app) as client:
        ok = client.post("/api/common/login",
                         json={"username": "  comm_admin  ", "password": "AdminPass123"})
        # 密码含空格时不应被裁剪（用错密码验证行为一致）
        bad = client.post("/api/common/login",
                          json={"username": "comm_admin", "password": " AdminPass123 "})
    assert ok.status_code == 200
    assert bad.status_code == 401


def test_password_never_appears_in_logs(caplog):
    app, _, _ = _build()
    with _client(app) as client:
        with caplog.at_level(logging.INFO, logger="eldercare.api"):
            client.post("/api/common/login", json={"username": "comm_admin", "password": "AdminPass123"})
            client.post("/api/common/login", json={"username": "comm_admin", "password": "WrongPass123"})
    text = "\n".join(record.getMessage() for record in caplog.records)
    assert "AdminPass123" not in text
    assert "WrongPass123" not in text


# ---------------------------------------------------------------- logout
def test_logout_succeeds_without_or_with_malformed_token():
    # D8 口径：缺失 / 非 Bearer / 空 Bearer / 未发放令牌都返回统一成功，不暴露令牌状态。
    app, _, _ = _build()
    cases = ({}, {"Authorization": "Basic abc"}, {"Authorization": "Bearer "},
             {"Authorization": "Bearer not-issued"})
    with _client(app) as client:
        for headers in cases:
            response = client.post("/api/common/logout", headers=headers)
            assert response.status_code == 200, headers
            assert response.json()["data"] == {"logged_out": True}


def test_logout_response_does_not_reveal_token_validity():
    app, _, _ = _build()
    with _client(app) as client:
        token = client.post("/api/common/login",
                            json={"username": "comm_admin", "password": "AdminPass123"}).json()["data"]["token"]
        valid = client.post("/api/common/logout", headers=_bearer(token))
        invalid = client.post("/api/common/logout", headers=_bearer("never-issued"))
    assert (valid.status_code, valid.json()) == (invalid.status_code, invalid.json())


def test_logout_accepts_expired_token():
    now = [0.0]
    app, _, _ = _build(ttl=10, clock=lambda: now[0])
    with _client(app) as client:
        token = client.post("/api/common/login",
                            json={"username": "comm_admin", "password": "AdminPass123"}).json()["data"]["token"]
        now[0] = 100          # 超过 10 秒空闲期限
        out = client.post("/api/common/logout", headers=_bearer(token))
        assert out.status_code == 200
        assert out.json()["data"] == {"logged_out": True}
        assert client.get("/api/common/me", headers=_bearer(token)).status_code == 401


def test_logout_does_not_swallow_session_store_failure():
    # 幂等只针对"没有可撤销的令牌"；SessionStore 内部真实故障必须仍是 500，不能被宽泛 catch 吃掉。
    app, store, _ = _build()

    def boom(token):
        raise RuntimeError("SECRET_SESSION_STORE")

    store.logout = boom
    with _client(app) as client:
        response = client.post("/api/common/logout", headers=_bearer("any"))
    assert response.status_code == 500
    assert response.json()["code"] == "INTERNAL_ERROR"
    assert "SECRET_SESSION_STORE" not in response.text


def test_logout_returns_503_when_runtime_is_not_ready():
    from backend.errors import ResourceUnavailable

    app, _, _ = _build()
    app.dependency_overrides[get_runtime] = lambda: (_ for _ in ()).throw(
        ResourceUnavailable("SECRET_CONFIG"))
    with _client(app) as client:
        response = client.post("/api/common/logout")
    assert response.status_code == 503
    assert response.json()["code"] == "DEPENDENCY_UNAVAILABLE"
    assert "SECRET" not in response.text


def test_logout_invalidates_the_token():
    app, _, _ = _build()
    with _client(app) as client:
        token = client.post("/api/common/login",
                            json={"username": "comm_admin", "password": "AdminPass123"}).json()["data"]["token"]
        assert client.get("/api/common/me", headers=_bearer(token)).status_code == 200
        out = client.post("/api/common/logout", headers=_bearer(token))
        assert out.status_code == 200
        assert out.json()["data"] == {"logged_out": True}
        # 注销后原令牌必须无法再解析。
        assert client.get("/api/common/me", headers=_bearer(token)).status_code == 401


def test_logout_is_idempotent():
    app, _, _ = _build()
    with _client(app) as client:
        token = client.post("/api/common/login",
                            json={"username": "comm_admin", "password": "AdminPass123"}).json()["data"]["token"]
        first = client.post("/api/common/logout", headers=_bearer(token))
        second = client.post("/api/common/logout", headers=_bearer(token))
        # 从未存在过的令牌同样返回 200，不泄露存在性。
        third = client.post("/api/common/logout", headers=_bearer("never-issued"))
        # 连 Authorization 都不带也返回 200。
        fourth = client.post("/api/common/logout")
    assert (first.status_code, second.status_code, third.status_code,
            fourth.status_code) == (200, 200, 200, 200)
    assert second.json()["data"] == {"logged_out": True}


def test_logout_does_not_affect_other_sessions():
    app, _, _ = _build()
    with _client(app) as client:
        first = client.post("/api/common/login",
                            json={"username": "comm_admin", "password": "AdminPass123"}).json()["data"]["token"]
        second = client.post("/api/common/login",
                             json={"username": "caregiver1", "password": "CarePass123"}).json()["data"]["token"]
        client.post("/api/common/logout", headers=_bearer(first))
        assert client.get("/api/common/me", headers=_bearer(first)).status_code == 401
        survivor = client.get("/api/common/me", headers=_bearer(second))
    assert survivor.status_code == 200
    assert survivor.json()["data"]["user_id"] == 102


def test_same_user_two_logins_are_independent_sessions():
    app, _, _ = _build()
    with _client(app) as client:
        a = client.post("/api/common/login",
                        json={"username": "comm_admin", "password": "AdminPass123"}).json()["data"]["token"]
        b = client.post("/api/common/login",
                        json={"username": "comm_admin", "password": "AdminPass123"}).json()["data"]["token"]
        assert a != b
        client.post("/api/common/logout", headers=_bearer(a))
        assert client.get("/api/common/me", headers=_bearer(a)).status_code == 401
        assert client.get("/api/common/me", headers=_bearer(b)).status_code == 200


# ---------------------------------------------------------------- me
def test_me_requires_authentication():
    app, _, _ = _build()
    with _client(app) as client:
        assert client.get("/api/common/me").status_code == 401
        assert client.get("/api/common/me", headers=_bearer("bad")).status_code == 401


def test_me_does_not_return_real_name_without_authentication():
    app, _, _ = _build()
    with _client(app) as client:
        response = client.get("/api/common/me")
        # 认证失败不得先开数据库会话（actor 排在 session 之前）。
        assert app.state.runtime.database.sessions == 0
    assert response.status_code == 401
    assert "real_name" not in response.text


def test_me_returns_identity_and_permissions():
    app, _, _ = _build()
    with _client(app) as client:
        token = client.post("/api/common/login",
                            json={"username": "comm_admin", "password": "AdminPass123"}).json()["data"]["token"]
        body = client.get("/api/common/me", headers=_bearer(token)).json()
        # actor 与路由复用同一个 function-scope 会话，real_name 不会另开事务。
        assert app.state.runtime.database.sessions == 1
    data = body["data"]
    assert body["code"] == "SUCCESS"
    assert data["user_id"] == 101
    assert data["username"] == "comm_admin"
    assert data["real_name"] == "张秀兰"
    assert data["role_code"] == "COMMUNITY_ADMIN"
    assert data["org_id"] == 21
    assert data["audit_org"] == "阳光社区"
    assert isinstance(data["permissions"], list) and data["permissions"]
    assert set(data["permissions"]) <= set(ALL_ACTIONS)


def test_me_returns_real_name_and_tolerates_missing_row():
    # 101=张秀兰；102 返回 None 代表"按 user_id 查不到行"（不是数据库存储 NULL）。
    app, _, _ = _build()
    with _client(app) as client:
        admin_token = client.post("/api/common/login",
                                  json={"username": "comm_admin", "password": "AdminPass123"}).json()["data"]["token"]
        caregiver_token = client.post("/api/common/login",
                                      json={"username": "caregiver1", "password": "CarePass123"}).json()["data"]["token"]
        admin = client.get("/api/common/me", headers=_bearer(admin_token)).json()["data"]
        caregiver = client.get("/api/common/me", headers=_bearer(caregiver_token)).json()["data"]
    assert admin["real_name"] == "张秀兰"
    assert "real_name" in caregiver and caregiver["real_name"] is None


def test_real_name_query_is_parameterized_and_scoped():
    """SQL 形状/参数断言：防止测试替身掩盖查错表、查错列或拼接 ID 的回归。"""
    from backend.modules.common import _real_name

    captured = {}

    class CaptureSession:
        def scalar(self, statement, params=None):
            captured["sql"] = str(statement)
            captured["params"] = params
            return "张秀兰"

    assert _real_name(CaptureSession(), 101) == "张秀兰"
    sql = captured["sql"]
    assert "SELECT real_name FROM dbo.sys_user" in sql
    assert "user_id = :uid" in sql
    assert captured["params"] == {"uid": 101}
    assert "101" not in sql
    for forbidden in ("phone", "email", "password_hash", "auth_version"):
        assert forbidden not in sql.lower()


def test_me_real_name_uses_authenticated_actor_not_request_identity():
    # 客户端塞 X-User-Id 不能改变 real_name 的查询对象。
    app, _, _ = _build()
    with _client(app) as client:
        token = client.post("/api/common/login",
                            json={"username": "comm_admin", "password": "AdminPass123"}).json()["data"]["token"]
        data = client.get("/api/common/me",
                          headers={**_bearer(token), "X-User-Id": "102"}).json()["data"]
    assert data["user_id"] == 101
    assert data["real_name"] == "张秀兰"


def test_me_excludes_internal_fields():
    app, _, _ = _build()
    with _client(app) as client:
        token = client.post("/api/common/login",
                            json={"username": "comm_admin", "password": "AdminPass123"}).json()["data"]["token"]
        response = client.get("/api/common/me", headers=_bearer(token))
    data = response.json()["data"]
    # real_name 由受控 sys_user 查询返回；phone/email/auth_version 不属于必要身份信息。
    assert data["real_name"] == "张秀兰"
    for absent in ("phone", "email", "auth_version", "scope"):
        assert absent not in data
        assert f'"{absent}"' not in response.text
    # 凭据类字段不得出现（注意 account:password 是合法动作名，故只查精确键名）。
    for absent in ("password_hash", "password_salt"):
        assert absent not in response.text


def test_permissions_are_derived_from_real_rbac_matrix():
    app, _, _ = _build()
    with _client(app) as client:
        admin_token = client.post("/api/common/login",
                                  json={"username": "comm_admin", "password": "AdminPass123"}).json()["data"]["token"]
        caregiver_token = client.post("/api/common/login",
                                      json={"username": "caregiver1", "password": "CarePass123"}).json()["data"]["token"]
        admin = set(client.get("/api/common/me", headers=_bearer(admin_token)).json()["data"]["permissions"])
        caregiver = set(client.get("/api/common/me", headers=_bearer(caregiver_token)).json()["data"]["permissions"])
    # 与 roles.py 的真实矩阵一致，而不是静态表。
    assert "order:dispatch" in admin and "order:dispatch" not in caregiver
    assert "order:accept" in caregiver and "order:accept" not in admin
    assert "service_order:read" in admin and "service_order:read" in caregiver
    # 两个角色的权限集不是包含关系：管理员没有接单/签到，护工没有派单/建档。
    assert caregiver - admin and admin - caregiver
    assert "work:checkin" in caregiver - admin
    assert "order:dispatch" in admin - caregiver


# ---------------------------------------------------------------- 权限目录本身
def test_action_catalog_is_derived_and_deduplicated():
    actions = all_actions()
    assert len(actions) == len(set(actions))
    assert set(actions) == set(ALL_ACTIONS)
    assert all(":" in action for action in actions)
    # 抽样：业务动作与表级动作都在
    for expected in ("order:dispatch", "work:review", "service_order:read",
                     "subsidy:audit", "rectification:create"):
        assert expected in actions


def test_permissions_of_is_empty_when_identity_binding_is_missing():
    # require() 先校验身份绑定：ELDER 缺 elder_id 时任何动作都过不了。
    unbound = Principal(999, "unbound", "ELDER")
    assert permissions_of(unbound) == []


def test_permissions_does_not_hide_unexpected_guard_failures(monkeypatch, caplog):
    from backend.modules import common

    app, _, _ = _build()
    with _client(app) as client:
        token = client.post("/api/common/login",
                            json={"username": "comm_admin", "password": "AdminPass123"}).json()["data"]["token"]

        def broken_guard(actor, action):
            raise RuntimeError("SECRET_GUARD_SQL_PASSWORD")

        monkeypatch.setattr(common, "require", broken_guard)
        with caplog.at_level(logging.INFO, logger="eldercare.api"):
            response = client.get("/api/common/me", headers=_bearer(token))
    assert response.status_code == 500
    assert response.json()["code"] == "INTERNAL_ERROR"
    assert "SECRET_GUARD" not in response.text
    assert "SECRET_GUARD" not in caplog.text


# ---------------------------------------------------------------- 依赖与内部错误
def test_login_returns_503_when_runtime_is_not_ready():
    from backend.errors import ResourceUnavailable

    app, _, _ = _build()
    app.dependency_overrides[get_runtime] = lambda: (_ for _ in ()).throw(
        ResourceUnavailable("SECRET_CONFIG"))
    with _client(app) as client:
        response = client.post("/api/common/login",
                               json={"username": "comm_admin", "password": "AdminPass123"})
    assert response.status_code == 503
    assert response.json()["code"] == "DEPENDENCY_UNAVAILABLE"
    assert "SECRET" not in response.text


def test_login_does_not_swallow_database_errors():
    from sqlalchemy.exc import OperationalError

    app, _, login_service = _build()

    def boom(username, password):
        raise OperationalError("SELECT 1", {"pwd": "SECRET_PASSWORD"}, RuntimeError("down"))

    login_service.login = boom
    with _client(app) as client:
        response = client.post("/api/common/login",
                               json={"username": "comm_admin", "password": "AdminPass123"})
    # 数据库故障不能被当成"认证失败"（否则会误导用户重试密码）。
    assert response.status_code == 500
    assert response.json()["code"] == "INTERNAL_ERROR"
    for leaked in ("SECRET_PASSWORD", "SELECT 1", "down"):
        assert leaked not in response.text
