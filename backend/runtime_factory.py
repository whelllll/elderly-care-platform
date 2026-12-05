"""server profile 的真实资源装配。

职责边界
--------
本模块只做**组装**，不实现任何业务或认证逻辑：

* ``Database`` / ``LoginService`` / ``SessionStore`` 全部来自 ``persistence_python``,原样复用；
* 事务边界仍由 ``Database.session()`` 负责，本模块不调用 ``begin``/``commit``；
* 令牌仍由 ``SessionStore`` 生成与校验，本模块不解析、不缓存、不新增凭据。

为什么必须显式
--------------
缺少 ``ELDERCARE_DATABASE_URL`` 时**抛错让进程起不来**，绝不降级为 bootstrap。
静默降级会让"以为在跑真库、实际所有接口 503"这类事故完全看不出来。

单 Worker 约束
--------------
``SessionStore`` 是进程内字典（``security/session.py``）。多 worker 时令牌只在其中一个
进程有效，表现为随机 401 且不可复现。因此 server profile 必须以 ``--workers 1`` 运行，
本模块不提供任何"多进程看起来也能用"的假象。
"""
import json
import os
from pathlib import Path

from .config import Settings
from .runtime import Runtime, RuntimeConfigurationError
from .server import ensure_single_worker
from persistence_python.db import Database
from persistence_python.security import LoginService, SessionStore

DATABASE_URL_ENV = "ELDERCARE_DATABASE_URL"


def database_url() -> str:
    """读取并校验连接串。只校验"存在且非空"，协议与库名由 ``Database`` 继续校验。"""
    url = os.environ.get(DATABASE_URL_ENV)
    if url is None or not url.strip():
        raise RuntimeConfigurationError(
            f"server profile 必须提供 {DATABASE_URL_ENV}；拒绝以缺省配置启动。")
    return url.strip()


def load_organization_names(settings: Settings) -> dict[str, str]:
    """读取 ``{username: 审核单位名称}``，用于 ``Principal.audit_org``。

    这是服务端配置，绝不接受客户端提交。文件缺失或格式错误一律启动期失败，
    因为错误的值会静默污染 M3/M5 的审核单位留痕。
    """
    path = settings.organization_names_file
    if path is None:
        return {}
    try:
        raw = Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        raise RuntimeConfigurationError("无法读取 organization_names 文件。") from None
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        raise RuntimeConfigurationError("organization_names 文件不是合法 JSON。") from None
    if not isinstance(data, dict) or not all(
            isinstance(key, str) and isinstance(value, str) for key, value in data.items()):
        raise RuntimeConfigurationError(
            "organization_names 必须是 {username: 单位名称} 的字符串映射。")
    return data


def _close_safely(database) -> None:
    """构造失败后的回收。清理本身失败也不得掩盖原始错误。"""
    try:
        database.close()
    except Exception:
        # 清理失败也可能包含驱动凭据；仍以固定错误退出，不输出异常链。
        pass


def build_runtime(settings: Settings) -> Runtime:
    """装配真实 Database + LoginService + SessionStore。

    连接与 22 表反射发生在 ``Runtime.start() -> database.initialize()``;
    构造本函数**不会**建立数据库连接，因此导入本模块也不会产生副作用。
    """
    if settings.profile != "server":
        raise RuntimeConfigurationError("build_runtime 只用于 server profile。")

    # 单 Worker 护栏必须在读取连接串之前：spawn 子进程应当在这里就被拒绝，
    # 不该先读 URL（否则日志/错误里会暴露"它已经走到读配置这一步"）。
    ensure_single_worker()
    url = database_url()
    organization_names = load_organization_names(settings)
    database = None
    try:
        database = Database(url)
        login = LoginService(database, organization_names=organization_names)
        sessions = SessionStore(login,
                                ttl_seconds=settings.session_idle_seconds,
                                max_lifetime_seconds=settings.session_max_seconds)
        return Runtime(database, sessions, initializer=database.initialize)
    except RuntimeConfigurationError:
        # 已经是脱敏后的可操作错误，保留文案（仍需回收已建引擎）。
        if database is not None:
            _close_safely(database)
        raise
    except Exception:
        if database is not None:
            _close_safely(database)
        raise RuntimeConfigurationError("server Runtime 资源装配失败，请检查数据库及服务端配置。") from None
