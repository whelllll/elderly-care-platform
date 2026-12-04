"""No raw exception messages, SQL, validation inputs, or tracebacks in HTTP/logs."""
import logging

from fastapi.exceptions import RequestValidationError, ResponseValidationError
from starlette.exceptions import HTTPException
from sqlalchemy.exc import SQLAlchemyError

from persistence_python.errors import AccessDenied, AuthenticationError
from .responses import error

logger = logging.getLogger("eldercare.api.errors")


class ResourceUnavailable(RuntimeError):
    pass


def register_handlers(app):
    @app.exception_handler(AuthenticationError)
    async def authentication(request, exc):
        return error(request, 401, "authentication", "需要有效登录会话。")

    @app.exception_handler(AccessDenied)
    async def denied(request, exc):
        return error(request, 403, "access_denied", "不允许访问该资源。")

    @app.exception_handler(ResourceUnavailable)
    async def unavailable(request, exc):
        return error(request, 503, "unavailable", "所需资源尚未就绪。")

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request, exc):
        # Do not reflect passwords/body/query values from Pydantic's input/ctx/msg.
        return error(request, 422, "validation", "请求参数不合法。",
                     {"error_count": len(exc.errors())})

    @app.exception_handler(HTTPException)
    async def http_error(request, exc):
        category = {401: "authentication", 403: "access_denied", 422: "validation",
                    503: "unavailable"}.get(exc.status_code, "http_error")
        return error(request, exc.status_code, category, "HTTP请求未完成。")

    async def internal(request, exc):
        logger.error("request_id=%s category=%s", getattr(request.state, "request_id", ""),
                     "response_validation" if isinstance(exc, ResponseValidationError)
                     else "database_error" if isinstance(exc, SQLAlchemyError) else "internal")
        return error(request, 500, "internal", "服务器暂时无法完成请求。")

    app.add_exception_handler(ResponseValidationError, internal)
    app.add_exception_handler(Exception, internal)
