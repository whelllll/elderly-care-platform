"""Application factory.

三档运行模式：

* ``bootstrap``（默认）：不读数据库、不装配资源，``/health/ready`` 恒 503。
* ``test``：只允许注入替身资源，供无数据库测试使用。
* ``server``：由 ``runtime_factory.build_runtime`` 装配真实 Database + SessionStore。

``server`` 档位的装配失败**必须让进程起不来**，绝不降级为 bootstrap。
"""
from contextlib import asynccontextmanager
from collections.abc import Callable, Sequence

from fastapi import FastAPI
from starlette.concurrency import run_in_threadpool
from starlette.middleware.cors import CORSMiddleware

from .config import Settings
from .runtime import Runtime, RuntimeConfigurationError
from .registry import RouterProvider, register_modules
from .logging import RequestLogMiddleware
from .errors import SanitizedErrorMiddleware, register_handlers
from .modules.health import router as health_router


def _collect_providers(settings: Settings,
                       router_providers: Sequence[RouterProvider]) -> list[RouterProvider]:
    """补齐模块路由。

    bootstrap/test 保持"只认显式传入"（既有测试依赖该语义）；
    server 额外从 ``module_index`` 取已实现的模块，缺实现则显式报错。
    """
    providers = list(router_providers)
    if settings.profile != "server":
        return providers

    from .module_index import available_providers      # 延迟导入：非 server 路径不引入
    index = available_providers()
    supplied = {provider.name for provider in providers}
    for name in settings.enabled_modules:
        if name in supplied:
            continue
        provider = index.get(name)
        if provider is None:
            raise RuntimeConfigurationError(
                f"模块 {name!r} 尚无路由实现，不能启用；已实现模块：{sorted(index) or '无'}")
        providers.append(provider)
        supplied.add(name)
    return providers


def create_app(settings: Settings | None = None, *,
               runtime_factory: Callable[[], Runtime] | None = None,
               router_providers: Sequence[RouterProvider] = ()) -> FastAPI:
    settings = settings or Settings.from_env()
    if runtime_factory is not None and settings.profile != "test":
        raise ValueError("A1 accepts injected resources only in the explicit test profile")

    providers = _collect_providers(settings, router_providers)

    @asynccontextmanager
    async def lifespan(app):
        runtime = None
        app.state.runtime = None
        factory = runtime_factory
        if factory is None and settings.profile == "server":
            # 延迟导入：bootstrap 路径不应把持久层依赖带进来。
            from .runtime_factory import build_runtime
            factory = lambda: build_runtime(settings)
        try:
            if settings.enabled_modules and factory is None:
                raise ValueError("Enabled protected modules require explicit test resources in A1")
            if factory is not None:
                try:
                    runtime = await run_in_threadpool(factory)
                    await run_in_threadpool(runtime.start)
                except RuntimeConfigurationError:
                    # 装配层已输出"固定文案 + 已切断异常链"的可操作错误
                    # （缺 URL / 单 Worker 被拒 / 初始化失败等）。再泛化一次会把
                    # "请检查 --workers" 变成"请检查数据库"，反而误导运维。
                    raise
                except Exception:
                    if settings.profile == "server":
                        raise RuntimeConfigurationError(
                            "server Runtime 启动失败，详情已脱敏；请检查服务端配置。") from None
                    raise
                app.state.runtime = runtime
            yield
        finally:
            app.state.runtime = None
            if runtime is not None:
                try:
                    await run_in_threadpool(runtime.close)
                except RuntimeConfigurationError:
                    raise
                except Exception:
                    if settings.profile == "server":
                        raise RuntimeConfigurationError("server Runtime 资源关闭失败。") from None
                    raise

    app = FastAPI(title="ElderCare API bootstrap (A1)", lifespan=lifespan)
    app.state.settings = settings
    app.state.runtime = None
    register_handlers(app)
    # 先加内层错误中间件，再加 RequestLog，保证 request_id 已生成后再兜异常；
    # 这样未处理异常不会被 ServerErrorMiddleware 在响应后再次抛出并写入 Uvicorn 日志。
    app.add_middleware(SanitizedErrorMiddleware)
    app.add_middleware(RequestLogMiddleware)
    if settings.cors_origins:
        # 后添加 = 更外层：预检在进入路由与鉴权依赖之前就被 CORS 中间件处理，
        # 因此 OPTIONS 不会触发 401，也不会被业务日志记成一条失败请求。
        # 来源、方法、请求头全部来自配置，且配置层已拒绝通配符。
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(settings.cors_origins),
            # 凭据走 Authorization 头而非 Cookie，因此关闭 credentials：
            # 一旦开启，浏览器会要求 ACAO 不能是通配，且会附带 Cookie，属不必要的放大。
            allow_credentials=False,
            allow_methods=list(settings.cors_allow_methods),
            allow_headers=list(settings.cors_allow_headers),
            expose_headers=["X-Request-ID"],
            max_age=600,
        )
    app.include_router(health_router, tags=["health"])
    register_modules(app, settings, providers)
    return app
