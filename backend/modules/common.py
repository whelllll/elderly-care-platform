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

from ..dependencies import CurrentPrincipal, extract_token, get_runtime
from ..responses import error, success
from ..runtime import Runtime
from persistence_python.errors import AuthenticationError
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
    except Exception:      # require() 只以 AccessDenied/AuthenticationError 表达"不可"
        return False


def permissions_of(actor: Principal) -> list[str]:
    """当前账号可执行的动作列表（平铺数组）。

    注意：``require()`` 会先校验身份绑定，因此"身份绑定不完整"的账号会得到**空集**——
    这是既有语义，不是 bug；前端不应据此推断"该角色没有任何权限"。
    """
    return [action for action in ALL_ACTIONS if _allowed(actor, action)]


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
    try:
        token = runtime.sessions.login(payload.username, payload.password)
    except AuthenticationError:
        # 统一文案：不区分"账号不存在 / 密码错 / 停用 / 锁定"，防账号枚举。
        return error(request, 401, "authentication", LOGIN_FAILED_MESSAGE)
    finally:
        # 无论成败都不缓存登录响应（响应体含令牌）。
        response.headers["Cache-Control"] = "no-store"
        response.headers["Pragma"] = "no-cache"

    return success(request, {
        "token": token,
        "token_type": "Bearer",
        "expires_in": request.app.state.settings.session_idle_seconds,
    }, message="登录成功")


@router.post("/logout")
def logout(request: Request,
           token: Annotated[str, Depends(extract_token)],
           runtime: Annotated[Runtime, Depends(get_runtime)]):
    """注销当前令牌。

    幂等：只按令牌字面值删除会话，不要求该会话仍然有效。因此
    * 从未存在 / 已过期 / 已注销的令牌 → 仍返回 200，前端不会卡在 401；
    * 不泄露"该令牌是否存在";
    * 完全不影响其它用户的会话（每个令牌对应一条独立记录）。
    """
    runtime.sessions.logout(token)
    return success(request, {"logged_out": True}, message="已退出登录")


@router.get("/me")
def me(request: Request, actor: CurrentPrincipal):
    """当前登录身份 + 动态计算的权限列表。

    **不含** ``real_name`` / ``phone`` / ``email``:它们不在 ``Principal`` 里，
    返回它们需要额外一次 sys_user 查询或改动公共组件，属待确认事项（D1）。
    **不含** ``scope``:方案A 下它恒为空集，给出去会让人误以为存在行政范围控制。
    """
    return success(request, {
        "user_id": actor.user_id,
        "username": actor.username,
        "role_code": actor.role_code,
        "org_id": actor.org_id,
        "elder_id": actor.elder_id,
        "caregiver_id": actor.caregiver_id,
        "audit_org": actor.audit_org,
        # 形态（平铺数组）为临时取值，待成员4 确认（D2）；若改为分组只改这一处。
        "permissions": permissions_of(actor),
    })
