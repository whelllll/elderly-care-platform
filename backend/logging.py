"""ASGI access log: only server-generated ID and non-sensitive metadata."""
import logging
from time import perf_counter
from uuid import uuid4

logger = logging.getLogger("eldercare.api.access")


class RequestLogMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        request_id = uuid4().hex
        scope.setdefault("state", {})["request_id"] = request_id
        status = 500
        started = perf_counter()

        async def wrapped_send(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                headers = [(k, v) for k, v in message.get("headers", [])
                           if k.lower() != b"x-request-id"]
                message = {**message, "headers": headers + [(b"x-request-id", request_id.encode())]}
            await send(message)

        try:
            await self.app(scope, receive, wrapped_send)
        finally:
            route = scope.get("route")
            template = scope["state"].get("log_route_template", getattr(route, "path", "<unmatched>"))
            method = scope.get("method", "OTHER")
            if method not in {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"}:
                method = "OTHER"
            logger.info("request_id=%s method=%s route=%s status=%s duration_ms=%.3f",
                        request_id, method, template, status, (perf_counter() - started) * 1000)
