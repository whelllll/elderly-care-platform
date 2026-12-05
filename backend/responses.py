"""All provisional envelope keys and candidate codes live at this boundary."""
from typing import Any
import logging

from fastapi import Request
from fastapi.encoders import jsonable_encoder
from starlette.responses import JSONResponse


def success(request: Request, data: Any, message: str = "成功") -> dict:
    # Materialize before the function-scoped UoW exits; never return lazy ORM values.
    return {"code": request.app.state.settings.codes.success,
            "message": message, "data": jsonable_encoder(data)}


def error(request: Request, status: int, category: str, message: str,
          details: dict | None = None) -> JSONResponse:
    logging.getLogger("eldercare.api.errors").info(
        "request_id=%s category=%s", getattr(request.state, "request_id", ""), category)
    headers = {"X-Request-ID": getattr(request.state, "request_id", "")}
    if status == 401:
        headers["WWW-Authenticate"] = "Bearer"
    return JSONResponse(status_code=status, headers=headers, content={
        "code": getattr(request.app.state.settings.codes, category),
        "message": message, "details": details or {}})
