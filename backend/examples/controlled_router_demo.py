"""标准受控 Router 示例：可真实启动、可真实 curl 的完整调用链演示（P0.5a）。

启动（端口与成员4 已确认的开发端口一致）：

    python -m uvicorn backend.examples.controlled_router_demo:create_demo_app \
        --factory --host 127.0.0.1 --port 8000 --no-access-log

本示例固定使用 ``profile="test"`` + 注入的内存替身，因此：
* ``GET /health/ready`` 恒为 503 —— 这正是"示例而非真实服务"的自证；
* 所有数据来自内存，不连接 SQL Server，不代表真实业务验收。

演示的链路：

    HTTP Request
      → Authorization: Bearer <opaque>
      → extract_token（不解析 JWT）
      → SessionStore.resolve（替身）→ Principal（服务端构造，忽略客户端身份）
      → require(actor, "service_order:read")（真实 RBAC 函数）
      → 数据范围裁剪（位置演示，规则不复制）
      → Database.session()（替身，open/commit/rollback/close 可观察）
      → 仓储查询 → DTO 白名单 → 统一响应 code/message/data
"""
import logging
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Annotated, Callable, Literal

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from starlette.exceptions import HTTPException

from ..app import create_app
from ..config import Settings
from ..dependencies import CurrentPrincipal, RequestSession
from ..pagination import PageParams, PageResult
from ..registry import RouterProvider
from ..responses import success
from ..runtime import Runtime
from persistence_python.errors import AccessDenied, AuthenticationError
from persistence_python.permissions import require
from persistence_python.permissions.types import Principal

logger = logging.getLogger("eldercare.api.demo")


# --------------------------------------------------------------------------------------
# 1. 资源替身：只实现 Runtime 需要的结构接口，不连接任何数据库
# --------------------------------------------------------------------------------------
@dataclass
class DemoSession:
    """替身会话。只为证明"响应在会话关闭前完成物化"这一时序。"""

    closed: bool = False


class DemoDatabase:
    """``Database.session()`` 的结构替身：开→提交/回滚→关，事件可观察。"""

    def __init__(self):
        self.closed = False
        self.events: list[str] = []

    @contextmanager
    def session(self):
        session = DemoSession()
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


#: 示例令牌 → 服务端身份。真实实现里这一层是 ``SessionStore``,
#: 令牌由 ``login()`` 产生、由 ``resolve(session, token)`` 每次重读账号状态。
DEMO_PRINCIPALS: dict[str, Principal] = {
    "demo-admin-token": Principal(101, "demo_comm_admin", "COMMUNITY_ADMIN", org_id=21),
    "demo-caregiver-token": Principal(102, "demo_caregiver", "CAREGIVER", caregiver_id=401),
    "demo-elder-token": Principal(103, "demo_elder", "ELDER", elder_id=301),
}


class DemoSessionStore:
    """``SessionStore`` 的结构替身，与真实实现同构：只认已发放令牌。

    未知令牌一律 ``AuthenticationError`` → 401。**不实现 login**,
    登录端点属 P0.5b（T1 批准后接入），本示例不伪造它。
    """

    def login(self, username, password):
        raise AuthenticationError("示例未实现登录，演示令牌见 DEMO_PRINCIPALS。")

    def resolve(self, session, token):
        principal = DEMO_PRINCIPALS.get(token)
        if principal is None:
            raise AuthenticationError("登录会话已失效。")
        return principal

    def logout(self, token):
        # 幂等：不区分令牌是否存在，也不泄露存在性。
        return None


# --------------------------------------------------------------------------------------
# 2. 数据范围：仅演示"过滤器必须进入查询内部"的位置，不复制真实规则
# --------------------------------------------------------------------------------------
def demo_scope_only(actor: Principal, rows: list[dict]) -> list[dict]:
    """**演示用**范围裁剪，与真实 DataScope 规则不等价。

    真实规则在 ``persistence_python/permissions/data_scope.py:predicate()``,
    按表生成 SQLAlchemy 条件并下推到 SQL（ELDER/FAMILY 走 sys_user 绑定校验，
    CAREGIVER/ORG_MANAGER 走 dispatch_record 子查询）。这里只把"范围必须在取数之前
    生效、且必须与 COUNT 使用同一条件"摆到可见的位置。
    """
    if actor.role_code == "CAREGIVER":
        return [row for row in rows if row["caregiver_id"] == actor.caregiver_id]
    if actor.role_code in {"ELDER", "FAMILY"}:
        return [row for row in rows if row["elder_id"] == actor.elder_id]
    if actor.role_code == "ORG_MANAGER":
        return [row for row in rows if row["org_id"] == actor.org_id]
    return list(rows)          # 区域角色与 SYS_ADMIN 在方案A 下不做行政过滤


# --------------------------------------------------------------------------------------
# 3. 仓储：内存实现，字段名刻意对齐 M2 契约，便于日后替换成 Member2DAO
# --------------------------------------------------------------------------------------
def _seed_orders() -> list[dict]:
    return [
        {"order_id": 501, "elder_id": 301, "elder_name": "张秀兰", "service_id": 101,
         "service_name": "助餐服务", "order_status": "待派单", "appointment_time": "2030-01-05T09:00:00",
         "total_amount": "68.00", "duration_minutes": 60, "order_channel": "社区代下单",
         "confirm_status": "未确认", "caregiver_id": None, "org_id": 21},
        {"order_id": 502, "elder_id": 302, "elder_name": "李国强", "service_id": 102,
         "service_name": "助浴服务", "order_status": "待服务", "appointment_time": "2030-01-05T10:00:00",
         "total_amount": "120.00", "duration_minutes": 90, "order_channel": "电话",
         "confirm_status": "已确认", "caregiver_id": 401, "org_id": 22},
        {"order_id": 503, "elder_id": 301, "elder_name": "张秀兰", "service_id": 101,
         "service_name": "助餐服务", "order_status": "已完成", "appointment_time": "2030-01-03T09:00:00",
         "total_amount": "68.00", "duration_minutes": 60, "order_channel": "家属端",
         "confirm_status": "已确认", "caregiver_id": 401, "org_id": 21},
        {"order_id": 504, "elder_id": 303, "elder_name": "王淑珍", "service_id": 103,
         "service_name": "陪诊服务", "order_status": "待接单", "appointment_time": "2030-01-06T08:30:00",
         "total_amount": "200.00", "duration_minutes": 240, "order_channel": "社区代下单",
         "confirm_status": "未确认", "caregiver_id": 402, "org_id": 22},
        {"order_id": 505, "elder_id": 302, "elder_name": "李国强", "service_id": 104,
         "service_name": "家政保洁", "order_status": "服务中", "appointment_time": "2030-01-04T14:00:00",
         "total_amount": "150.00", "duration_minutes": 180, "order_channel": "电话",
         "confirm_status": "已确认", "caregiver_id": None, "org_id": 21},
    ]


#: DTO 白名单：显式列出可出网字段，绝不直接序列化仓储对象。
ORDER_FIELDS = ("order_id", "elder_id", "elder_name", "service_id", "service_name",
                "order_status", "appointment_time", "total_amount", "duration_minutes",
                "order_channel", "confirm_status")

OrderStatus = Literal["待派单", "待接单", "待服务", "服务中", "已完成", "已取消"]


class DemoOrderRepository:
    def __init__(self, rows: list[dict], scope: Callable[[Principal, list[dict]], list[dict]]):
        self._rows = rows
        self._scope = scope

    def _scoped(self, actor):
        return self._scope(actor, self._rows)

    def page(self, actor: Principal, *, page: int, size: int,
             status: str | None) -> tuple[list[dict], int]:
        """列表与总数使用**同一**范围 + 同一筛选条件——这是 M2 total 越权问题的正解形状。"""
        rows = self._scoped(actor)
        if status is not None:
            rows = [row for row in rows if row["order_status"] == status]
        total = len(rows)
        start = (page - 1) * size
        return rows[start:start + size], total

    def required(self, actor: Principal, order_id: int) -> dict:
        for row in self._scoped(actor):
            if row["order_id"] == order_id:
                return row
        # 不区分"不存在"与"不在范围内",避免越权探测。
        raise AccessDenied("记录不存在或不在当前数据范围。")

    def dispatch(self, actor: Principal, order_id: int, caregiver_id: int) -> int:
        row = self.required(actor, order_id)
        if row["order_status"] != "待派单":
            raise HTTPException(409, detail="当前订单状态不允许派单")
        row["order_status"] = "待接单"
        row["caregiver_id"] = caregiver_id
        return 900_000 + order_id        # 演示用派单号，真实实现取存储过程 OUTPUT DispatchID


@dataclass
class DemoState:
    """示例应用的单例状态。真实实现里由 Runtime 持有 Database / SessionStore。"""

    database: DemoDatabase = field(default_factory=DemoDatabase)
    sessions: DemoSessionStore = field(default_factory=DemoSessionStore)
    repository: DemoOrderRepository = field(
        default_factory=lambda: DemoOrderRepository(_seed_orders(), demo_scope_only))


# --------------------------------------------------------------------------------------
# 4. 请求模型
# --------------------------------------------------------------------------------------
class DispatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    caregiver_id: int = Field(gt=0)


class OrderListParams(PageParams):
    """订单列表查询模型。

    必须**继承** PageParams 而不是并列声明：``PageParams`` 带 ``extra="forbid"``,
    同路由上另起的查询参数会被它当成未知字段拒掉（表现为合法筛选也 422）。
    把筛选字段并入同一个模型后，支持什么、不支持什么由模型一处定义——
    ``keyword``/``org_id`` 未声明就会得到 422，而不是被静默忽略。
    """

    order_status: OrderStatus | None = None


# --------------------------------------------------------------------------------------
# 5. 路由：与 M1-M5 实现共用同一套依赖与响应封装
# --------------------------------------------------------------------------------------
def _dto(row: dict) -> dict:
    return {name: row[name] for name in ORDER_FIELDS}


def build_router(state: DemoState) -> APIRouter:
    router = APIRouter()

    @router.get("/orders")
    def list_orders(request: Request,
                    params: Annotated[OrderListParams, Query()],
                    session: RequestSession,
                    actor: CurrentPrincipal):
        # RBAC 用真实函数：动作名与 permissions/roles.py 一致，不新增规则。
        require(actor, "service_order:read")
        items, total = state.repository.page(actor, page=params.page, size=params.page_size,
                                            status=params.order_status)
        # 在会话内完成物化并校验，不返回懒加载对象。
        page = PageResult[dict](items=[_dto(row) for row in items], total=total,
                                page=params.page, page_size=params.page_size)
        logger.info("demo.list role=%s total=%s", actor.role_code, page.total)
        return success(request, page)

    @router.get("/orders/{order_id}")
    def order_detail(request: Request, order_id: int, session: RequestSession,
                     actor: CurrentPrincipal):
        require(actor, "service_order:read")
        return success(request, _dto(state.repository.required(actor, order_id)))

    @router.post("/orders/{order_id}/dispatch")
    def dispatch_order(request: Request, order_id: int, payload: DispatchRequest,
                       session: RequestSession, actor: CurrentPrincipal):
        # order:dispatch 在 roles.py 中仅 COMMUNITY_ADMIN——非该角色在此 403。
        require(actor, "order:dispatch")
        dispatch_id = state.repository.dispatch(actor, order_id, payload.caregiver_id)
        return success(request, {"order_id": order_id, "dispatch_id": dispatch_id},
                       message="派单成功")

    return router


# --------------------------------------------------------------------------------------
# 6. 应用工厂：uvicorn --factory 入口
# --------------------------------------------------------------------------------------
def build_demo_runtime(state: DemoState) -> Runtime:
    """把替身装进现有 Runtime 容器。真实实现换 ``build_runtime(settings)``（P0.5b）。"""
    return Runtime(state.database, state.sessions)


def create_demo_app() -> "object":
    state = DemoState()
    runtime = build_demo_runtime(state)
    app = create_app(
        # profile 必须为 test 才能注入资源——这是 A1 的既有护栏，示例不绕过它。
        Settings(profile="test", enabled_modules=("demo",)),
        runtime_factory=lambda: runtime,
        router_providers=(RouterProvider("demo", build_router(state), "/demo"),),
    )
    app.state.demo = state
    return app
