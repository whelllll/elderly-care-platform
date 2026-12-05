from fastapi import APIRouter, Request

from ..responses import success, error

router = APIRouter()


@router.get("/health/live")
def live(request: Request):
    return success(request, {"live": True})


@router.get("/health/ready")
def ready(request: Request):
    """就绪判定。

    只有 ``server`` 档位在真实资源已初始化时才返回 200。其余情况一律 503：
    * bootstrap 从未装配资源；
    * test 注入的是替身，替身就绪不等于真实数据库就绪。

    注意这是**启动期一次性证据**（``Database.initialize()`` 曾成功），
    不是持续连通性探针——运行中数据库掉线不会让它立刻变 503。
    """
    settings = request.app.state.settings
    runtime = request.app.state.runtime
    initialized = bool(runtime and runtime.initialized and not runtime.closed)
    if settings.profile == "server" and initialized:
        return success(request, {
            "ready": True,
            "profile": settings.profile,
            "enabled_modules": list(settings.enabled_modules),
        })
    return error(request, 503, "dependency_unavailable", "真实资源尚未验证就绪。", {
        "ready": False,
        "profile": settings.profile,
        "injected_resources_initialized": initialized,
    })
