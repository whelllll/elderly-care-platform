"""本地契约查看入口；未注入公共鉴权时业务端点返回503，不连接任何数据库。"""
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from .router import create_router


def create_app(open_context=None, service=None):
    app = FastAPI(title="M1接口契约开发预览", version="0.1.0")
    app.include_router(create_router(**({"open_context": open_context} if open_context else {}), service=service))

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc):
        detail = exc.detail if isinstance(exc.detail, dict) else {"code": "HTTP_ERROR", "message": str(exc.detail), "details": None}
        return JSONResponse(status_code=exc.status_code, content=detail, headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc):
        # 不回显请求体、身份证和密码等输入。
        return JSONResponse(status_code=422, content={"code": "VALIDATION_ERROR", "message": "请求参数不符合接口契约", "details": [{"field": ".".join(map(str, x["loc"])), "type": x["type"]} for x in exc.errors()]})

    return app


app = create_app()
