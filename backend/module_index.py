"""已实现的可挂载业务模块登记表。

server profile 只从这里取模块路由。这样"配置里写了 m2、但代码里其实没有 m2 路由"会变成
**启动期显式错误**,而不是一个静默 404——后者最难排查，因为进程看起来是健康的。

登记条件：模块路由已实现且有测试覆盖。本整合分支登记 common、M1、M2、M3、M4、M5。
"""
from .registry import RouterProvider


def available_providers() -> dict[str, RouterProvider]:
    """返回当前仓库**真正实现**了的模块路由（按模块名索引）。

    ``common`` 是公共认证面（login/logout/me），其中 login 必须匿名可访问，
    因此该 provider 的 ``require_auth=False``;保护由路由自身依赖提供
    （me 使用 ``CurrentPrincipal``；logout 使用可选 Bearer 提取以保持幂等）。

    ⚠️ 挂载方式（D7）仍待组长确认：若改为"common 常驻、不受 enabled_modules 控制",
    只需改本函数与 ``app._collect_providers`` 一处，路由本身不动。
    """
    from member1.api.public_router import provider as m1_provider
    from m3_backend.router import router as m3_router
    from .modules.common import router as common_router
    from .modules.m2.router import router as m2_router
    from .modules.m4.router import router as m4_router
    from .modules.m5.router import router as m5_router

    providers: dict[str, RouterProvider] = {
        "common": RouterProvider("common", common_router, "/common", require_auth=False),
        "m1": m1_provider,
        # M2 订单创建与主生命周期；全部需要认证。
        "m2": RouterProvider("m2", m2_router, "/m2"),
        "m3": RouterProvider("m3", m3_router, "/m3"),
        # M4 健康监测与应急响应：设备/体征/事件查询 + 事件登记/接单/闭环。
        "m4": RouterProvider("m4", m4_router, "/m4"),
        # M5 补贴与质量：查询复用 vw_M5_* 视图 + Member5DAO，写入薄层调
        # usp_M5_* 存储过程（52162/52177 等校验在库层）。真实联调验收待独立测试库。
        "m5": RouterProvider("m5", m5_router, "/m5"),
    }
    return providers
