"""M4 业务路由已注册到公共 provider 表（离线结构检查）。"""
from backend.module_index import available_providers


def test_m4_provider_is_registered_with_m4_prefix():
    providers = available_providers()
    assert "m4" in providers
    provider = providers["m4"]
    assert provider.name == "m4"
    assert provider.prefix == "/m4"
