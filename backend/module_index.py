"""已实现的可挂载业务模块登记表。

server profile 只从这里取模块路由。这样"配置里写了 m2、但代码里其实没有 m2 路由"会变成
**启动期显式错误**,而不是一个静默 404——后者最难排查，因为进程看起来是健康的。

M2 路由落地时，在此登记：``RouterProvider("m2", m2_router, "/m2")``。
"""
from .registry import RouterProvider


def available_providers() -> dict[str, RouterProvider]:
    """返回当前仓库**真正实现**了的模块路由（按模块名索引）。

    目前为空：``/api/m2/*`` 尚未实现（属下一阶段），``/api/common/*`` 亦未实现。
    因此 server profile 若启用 ``m2`` 会得到明确的启动期错误。
    """
    providers: dict[str, RouterProvider] = {}
    return providers
