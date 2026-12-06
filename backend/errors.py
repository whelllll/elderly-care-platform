"""统一异常处理：HTTP 状态码与业务码分离，对外不泄露 SQL / 凭据 / 堆栈。

设计要点
--------
1. **一处映射**：HTTP 状态码 → (业务码字段名, 固定文案) 只在本模块的
   ``HTTP_STATUS_POLICY`` 里定义，路由与其它模块不得硬编码业务码字符串。
2. **不透传 detail**：``HTTPException.detail`` 可能被人塞进 SQL 或内部路径，
   一律丢弃。业务冲突的具体说明应由路由通过受控字段表达，而不是异常文本。
3. **不泄露内部信息**：未知异常只回固定文案；`SQLAlchemyError` 的消息、
   绑定参数与连接串都不出网，日志里也只记录固定分类，不记异常原文。
4. **422 保留必要明细**：只回错误条数，不回显字段值（登录请求体里可能有密码）。
"""
import logging

import pyodbc
from fastapi.exceptions import RequestValidationError, ResponseValidationError
from starlette.exceptions import HTTPException
from starlette.requests import Request
from sqlalchemy.exc import SQLAlchemyError

from persistence_python.errors import AccessDenied, AuthenticationError
from .conflicts import BusinessConflict
from .responses import error

logger = logging.getLogger("eldercare.api.errors")


class ResourceUnavailable(RuntimeError):
    """请求所需的依赖资源尚未就绪（Runtime 未初始化等）→ 503。"""


# 状态码 → (ResponseCodes 字段名, 固定文案)。未列出的状态按 4xx/5xx 归类兜底。
HTTP_STATUS_POLICY: dict[int, tuple[str, str]] = {
    400: ("validation", "请求无法完成。"),
    401: ("authentication", "需要有效登录会话。"),
    403: ("access_denied", "不允许访问该资源。"),
    404: ("not_found", "请求的资源不存在。"),
    # 405 没有独立业务码：方法不被支持属于"请求形式不被接受",归 VALIDATION_ERROR。
    # 若后续要区分，需组长在公共规范里新增码，不在本模块私自扩展。
    405: ("validation", "该资源不支持此请求方法。"),
    409: ("conflict", "当前状态不允许该操作。"),
    413: ("validation", "请求体过大。"),
    415: ("validation", "不支持的请求内容类型。"),
    422: ("validation", "请求参数不合法。"),
    # 429 目前不会触发（未实现限流）；预留映射，避免将来落回兜底码。
    429: ("validation", "请求过于频繁。"),
    500: ("internal", "服务器暂时无法完成请求。"),
    501: ("internal", "服务器暂时无法完成请求。"),
    502: ("dependency_unavailable", "依赖服务不可用，请稍后重试。"),
    503: ("dependency_unavailable", "依赖服务不可用，请稍后重试。"),
    504: ("dependency_unavailable", "依赖服务不可用，请稍后重试。"),
}

FALLBACK_4XX = ("validation", "请求无法完成。")
FALLBACK_5XX = ("internal", "服务器暂时无法完成请求。")


def policy_for(status_code: int) -> tuple[str, str]:
    """返回 (业务码字段名, 固定文案)。不读取、不反射任何异常文本。"""
    known = HTTP_STATUS_POLICY.get(status_code)
    if known is not None:
        return known
    return FALLBACK_4XX if 400 <= status_code < 500 else FALLBACK_5XX


def error_category(exc) -> str:
    """固定故障分类；只用于日志，不读取异常文本/SQL/参数。"""
    if isinstance(exc, ResponseValidationError):
        return "response_validation"
    if isinstance(exc, SQLAlchemyError):
        return "database_error"
    if isinstance(exc, pyodbc.Error):
        return "database_driver"
    return "internal"


class SanitizedErrorMiddleware:
    """纯 ASGI 错误边界：覆盖响应、BackgroundTask 与流式响应的完整生命周期。

    为什么不用 ``BaseHTTPMiddleware``：它只能包住 ``call_next`` 返回响应对象的阶段，
    响应体迭代完成后的 BackgroundTask 异常、以及首段 body 之后才抛出的流式异常，
    都会绕过它并落入 Starlette ``ServerErrorMiddleware``（该中间件返回响应后仍会
    re-raise 原异常），最终由 Uvicorn 打印原始异常/SQL/参数。

    本中间件按 ASGI 消息跟踪状态：

    - ``http.response.start`` 之前异常：记录固定 request_id/category，返回脱敏 500，
      不再 re-raise；
    - 响应已完整发送后的 BackgroundTask 异常：只记录固定分类，不再发送第二个响应，
      也不把原始异常交给服务器日志；
    - 响应已开始但未完成（流式中途异常）：记录固定分类后抛出**不含原始上下文**的
      ``RuntimeError``，让服务器/客户端看到传输失败，而不是伪装成完整响应；
    - ``send`` 自身失败（客户端断开等传输错误）：原样传播，不伪装成业务 500。
    """

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        response_started = False
        response_complete = False
        transport_error = False

        async def tracked_send(message):
            nonlocal response_started, response_complete, transport_error
            if message["type"] == "http.response.start":
                response_started = True
            elif message["type"] == "http.response.body" and not message.get("more_body", False):
                response_complete = True
            try:
                await send(message)
            except BaseException:
                transport_error = True
                raise

        request = Request(scope)
        try:
            await self.app(scope, receive, tracked_send)
        except Exception as exc:  # noqa: BLE001 - ASGI 边界
            if transport_error:
                # 传输层错误不能被当成业务异常改写；否则会掩盖客户端断开/写入失败。
                raise
            category = error_category(exc)
            logger.error("request_id=%s category=%s",
                         getattr(request.state, "request_id", ""), category)
            if not response_started:
                code, message = HTTP_STATUS_POLICY[500]
                await error(request, 500, code, message)(scope, receive, send)
                return
            if response_complete:
                # BackgroundTask 在完整响应之后失败：不能再发 500，只留固定分类日志。
                return
            # 已开始但未完成：保留传输失败语义，但不把原始异常交给 Uvicorn。
            raise RuntimeError("response stream failed") from None

        if response_started and not response_complete:
            logger.error("request_id=%s category=internal",
                         getattr(request.state, "request_id", ""))
            raise RuntimeError("response incomplete") from None


def register_handlers(app):
    @app.exception_handler(BusinessConflict)
    async def business_conflict(request, exc):
        # 不调用实例上的 to_details（子类可覆写）；只接受精确类型 + 不可变快照。
        # safe_details 对子类、非 dict、额外键、内部校验异常一律返回 None。
        details = BusinessConflict.safe_details(exc)
        if type(details) is not dict or set(details) - {"reason_code", "resource_type", "resource_id"}:
            category, message = HTTP_STATUS_POLICY[500]
            return error(request, 500, category, message)
        category, message = HTTP_STATUS_POLICY[409]
        return error(request, 409, category, message, details)

    @app.exception_handler(AuthenticationError)
    async def authentication(request, exc):
        category, message = HTTP_STATUS_POLICY[401]
        return error(request, 401, category, message)

    @app.exception_handler(AccessDenied)
    async def denied(request, exc):
        category, message = HTTP_STATUS_POLICY[403]
        return error(request, 403, category, message)

    @app.exception_handler(ResourceUnavailable)
    async def unavailable(request, exc):
        category, message = HTTP_STATUS_POLICY[503]
        # details 只保留"哪一项没就绪"这种非敏感诊断信息，由调用方显式给出；
        # 这里不带异常文本，避免把配置细节带出去。
        return error(request, 503, category, message, {"ready": False})

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request, exc):
        # 只回条数：Pydantic 的 input/ctx/msg 可能包含请求体原值（密码、Token）。
        category, message = HTTP_STATUS_POLICY[422]
        return error(request, 422, category, message, {"error_count": len(exc.errors())})

    @app.exception_handler(HTTPException)
    async def http_exception(request, exc):
        category, message = policy_for(exc.status_code)
        # 刻意丢弃 exc.detail：它可能包含 SQL、内部路径或用户输入。
        return error(request, exc.status_code, category, message)

    async def internal(request, exc):
        logger.error("request_id=%s category=%s", getattr(request.state, "request_id", ""),
                     "response_validation" if isinstance(exc, ResponseValidationError)
                     else "database_error" if isinstance(exc, SQLAlchemyError) else "internal")
        category, message = HTTP_STATUS_POLICY[500]
        return error(request, 500, category, message)

    app.add_exception_handler(ResponseValidationError, internal)
    app.add_exception_handler(Exception, internal)
