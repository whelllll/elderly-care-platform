"""Application factory. A1 intentionally provides no real DB runtime factory."""
from contextlib import asynccontextmanager
from collections.abc import Callable, Sequence

from fastapi import FastAPI
from starlette.concurrency import run_in_threadpool

from .config import Settings
from .runtime import Runtime
from .registry import RouterProvider, register_modules
from .logging import RequestLogMiddleware
from .errors import register_handlers
from .modules.health import router as health_router


def create_app(settings: Settings | None = None, *,
               runtime_factory: Callable[[], Runtime] | None = None,
               router_providers: Sequence[RouterProvider] = ()) -> FastAPI:
    settings = settings or Settings.from_env()
    if runtime_factory is not None and settings.profile != "test":
        raise ValueError("A1 accepts injected resources only in the explicit test profile")

    @asynccontextmanager
    async def lifespan(app):
        runtime = None
        app.state.runtime = None
        try:
            if settings.enabled_modules and runtime_factory is None:
                raise ValueError("Enabled protected modules require explicit test resources in A1")
            if runtime_factory is not None:
                runtime = await run_in_threadpool(runtime_factory)
                await run_in_threadpool(runtime.start)
                app.state.runtime = runtime
            yield
        finally:
            app.state.runtime = None
            if runtime is not None:
                await run_in_threadpool(runtime.close)

    app = FastAPI(title="ElderCare API bootstrap (A1)", lifespan=lifespan)
    app.state.settings = settings
    app.state.runtime = None
    register_handlers(app)
    app.add_middleware(RequestLogMiddleware)
    app.include_router(health_router, tags=["health"])
    register_modules(app, settings, router_providers)
    return app
