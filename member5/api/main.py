# -*- coding: utf-8 -*-
"""M5 接口独立运行入口（联调演示用）。

用法：
    set ELDERCARE_DB_NAME=ElderCareIntegration
    python -m uvicorn main:app --port 8600 --app-dir member5/api
文档：http://localhost:8600/docs

成员2 的统一 FastAPI 工程就绪后，m5_router.router 直接挂载进公共 app；
本 main.py 仅为 M5 独立自测入口，不作为公共后端基准。
异常处理器实现错误响应顶层 code/message/details（组长 2026-12-04 规范），
并入公共工程时应由公共 app 的统一异常处理器提供同等行为。
"""
from fastapi import FastAPI, Request
from fastapi.exceptions import HTTPException, RequestValidationError
from fastapi.responses import JSONResponse

from m5_router import router  # 独立自测入口用顶层导入；并入公共工程时直接挂载 m5_router.router

app = FastAPI(title="颐养通 M5 补贴与质量 API（只读查询）", version="0.2.0")
app.include_router(router)


@app.exception_handler(HTTPException)
async def unified_error_handler(request: Request, exc: HTTPException):
    """错误响应统一为顶层 code/message/details（去掉 FastAPI 默认的 detail 包裹层）。"""
    d = exc.detail if isinstance(exc.detail, dict) else {"code": exc.status_code,
                                                         "message": str(exc.detail), "details": {}}
    return JSONResponse(status_code=exc.status_code,
                        content={"code": d.get("code", exc.status_code),
                                 "message": d.get("message", ""),
                                 "details": d.get("details", {})})


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError):
    """请求参数校验错误同样统一为顶层 code/message/details。"""
    return JSONResponse(status_code=422,
                        content={"code": 422, "message": "请求参数校验失败",
                                 "details": {"errors": exc.errors()}})
