"""公共认证接口：login / logout / me。

复用边界（一条都不能越过）
-------------------------
* 密码校验：``LoginService.login`` → ``verify_password``（PBKDF2-HMAC-SHA256, 100000 轮）。
  本模块**不**做任何哈希运算，也不自行比较摘要。
* 账号枚举防护：``LoginService`` 内部对不存在的账号也执行一次等长 dummy hash 校验；
  本模块不做"用户不存在/密码错误"的区分，四类失败共用同一文案。
* 连续失败 5 次锁定 30 分钟：由 ``LoginService.login`` 在行锁内维护
  ``login_fail_count``/``lock_until``；本模块不新增计数、不改阈值。
* 令牌：只用 ``SessionStore.login/resolve/logout``;不解析 JWT、不缓存身份、不派生凭据。
* 权限：``permissions_of`` 遍历现有 RBAC 动作词表逐个调用 ``require()``,
  **不维护静态权限表**,``roles.py`` 一改自动跟随。

事务边界
--------
登录**不注入** ``RequestSession``:``LoginService.login`` 自己 ``with database.session()``
并在 ``sys_user`` 上加 ``WITH (UPDLOCK, HOLDLOCK)``。嵌进请求级 Session 会造成嵌套事务
并长时间锁住账号表。
"""
import logging
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import text

from ..dependencies import CurrentPrincipal, RequestSession, get_runtime
from ..responses import error, success
from ..runtime import Runtime
from persistence_python.errors import AccessDenied, AuthenticationError
from persistence_python.permissions.guards import require
from persistence_python.permissions.roles import BUSINESS, PUBLIC_READ, READ, WRITE
from persistence_python.permissions.types import Principal

logger = logging.getLogger("eldercare.api.common")

#: 登录失败的统一文案。四类失败（不存在 / 密码错 / 停用 / 锁定）共用，
#: 避免通过提示差异枚举账号。
LOGIN_FAILED_MESSAGE = "账号或密码错误，或账号当前不可用。"

router = APIRouter()


# ---------------------------------------------------------------- 权限目录
def all_actions() -> list[str]:
    """现有 RBAC 动作全集。

    从 ``roles.py`` 的 BUSINESS / READ / WRITE / PUBLIC_READ 派生，而不是硬编码 71 个字符串：
    词表变更时这里自动跟随，不会出现"静态表与 require() 不一致"的漂移。
    """
    tables = set(PUBLIC_READ)
    for actions in READ.values():
        tables |= set(actions)
    for actions in WRITE.values():
        tables |= set(actions)
    return sorted(set(BUSINESS)
                  | {table + ":read" for table in tables}
                  | {table + ":write" for table in tables})


ALL_ACTIONS: tuple[str, ...] = tuple(all_actions())


def _allowed(actor: Principal, action: str) -> bool:
    try:
        require(actor, action)
        return True
    except (AccessDenied, AuthenticationError):
        return False


def permissions_of(actor: Principal) -> list[str]:
    """当前账号可执行的动作列表（平铺数组）。

    注意：``require()`` 会先校验身份绑定，因此"身份绑定不完整"的账号会得到**空集**——
    这是既有语义，不是 bug；前端不应据此推断"该角色没有任何权限"。
    """
    return [action for action in ALL_ACTIONS if _allowed(actor, action)]


# ---------------------------------------------------------------- 受控查询 / 令牌提取
def _real_name(session, user_id: int):
    """当前账号的 ``real_name``（只查本人一行、只取一列，允许 NULL）。

    ``SysUser`` 是 ``DeferredReflection`` 模型：数据库反射前没有列属性，无数据库测试
    也无法访问 ``SysUser.real_name``。因此这里复用项目既有的参数化 SQL 方式直接读一列，
    避免把"反射完成后才可用"的 ORM 列引入 HTTP 层。

    WHERE 只用服务端认证得到的 ``user_id``，不接受客户端输入；不查询 phone/email。
    """
    return session.scalar(
        text("SELECT real_name FROM dbo.sys_user WHERE user_id = :uid"),
        {"uid": user_id},
    )


def _optional_bearer_token(request: Request) -> str | None:
    """只提取 Bearer 字面值，不抛异常。

    缺失、空值或非 Bearer 一律返回 ``None``。注销是幂等的：不能因为客户端没带合法
    令牌就返回 401，否则会暴露"令牌是否存在/格式是否正确"。
    """
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer":
        return None
    token = token.strip()
    return token or None


# ---------------------------------------------------------------- 请求模型
class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # 长度对齐 sys_user.username NVARCHAR(50)；密码上限 128，不 strip（空格可能是密码字符）。
    username: str = Field(min_length=1, max_length=50)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("username")
    @classmethod
    def strip_username(cls, value):
        stripped = value.strip()
        if not stripped:
            raise ValueError("用户名不能为空。")
        return stripped


# ---------------------------------------------------------------- 路由
@router.post("/login")
def login(payload: LoginRequest, request: Request, response: Response,
          runtime: Annotated[Runtime, Depends(get_runtime)]):
    """匿名可访问。成功签发不透明令牌，失败统一 401。"""
    cache_headers = {"Cache-Control": "no-store", "Pragma": "no-cache"}
    response.headers.update(cache_headers)
    try:
        token = runtime.sessions.login(payload.username, payload.password)
    except AuthenticationError:
        # 统一文案：不区分"账号不存在 / 密码错 / 停用 / 锁定"，防账号枚举。
        failure = error(request, 401, "authentication", LOGIN_FAILED_MESSAGE)
        # 显式 JSONResponse 不继承 FastAPI 的临时 Response 响应头。
        failure.headers.update(cache_headers)
        return failure

    return success(request, {
        "token": token,
        "token_type": "Bearer",
        "expires_in": request.app.state.settings.session_idle_seconds,
    }, message="登录成功")


@router.post("/logout")
def logout(request: Request,
           runtime: Annotated[Runtime, Depends(get_runtime)]):
    """注销当前令牌（幂等，不暴露令牌状态）。

    * 有效令牌：撤销对应会话；
    * 无效 / 过期 / 已撤销 / 缺失令牌：没有可撤销的会话，仍返回统一成功；
    * 重复注销不产生异常，也不影响其它用户的会话。

    只在取到 Bearer 字面值时才调用 ``SessionStore.logout``；不捕获宽泛异常——
    Runtime 未就绪仍由 ``get_runtime`` 映射为 503，SessionStore 内部真实故障仍是 500。
    """
    token = _optional_bearer_token(request)
    if token is not None:
        runtime.sessions.logout(token)
    return success(request, {"logged_out": True}, message="已退出登录")


@router.get("/me")
def me(request: Request, actor: CurrentPrincipal, session: RequestSession):
    """当前登录身份 + 动态计算的权限列表。

    ``real_name`` 通过当前请求的 Session 从 ``sys_user`` 受控查询（只查本人、只取一列，
    允许 NULL），不回写、不修改 ``Principal`` 结构。
    **不含** ``phone`` / ``email`` / ``auth_version``:不属于必要身份信息。
    **不含** ``scope``:方案A 下它恒为空集，给出去会让人误以为存在行政范围控制。
    """
    return success(request, {
        "user_id": actor.user_id,
        "username": actor.username,
        "real_name": _real_name(session, actor.user_id),
        "role_code": actor.role_code,
        "org_id": actor.org_id,
        "elder_id": actor.elder_id,
        "caregiver_id": actor.caregiver_id,
        "audit_org": actor.audit_org,
        # 形态（平铺数组）为临时取值，待成员4 确认（D2）；若改为分组只改这一处。
        "permissions": permissions_of(actor),
    })
