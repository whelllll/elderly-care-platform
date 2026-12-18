"""M3 标准社区目录：只读服务端配置，不来自业务数据表。

来源为项目已确认的种子社区枚举（member1/03_member1_test_data.sql 中
community_name 的五类取值）。仅用于前端选项，不从 caregiver、elder 或
service_org 记录反推，不提供写入或修改入口。
"""

STANDARD_COMMUNITIES: tuple[str, ...] = (
    "阳光社区",
    "幸福社区",
    "康宁社区",
    "春晖社区",
    "怡康社区",
)


def standard_communities() -> list[str]:
    """返回标准社区名称副本；调用方修改结果不会影响目录配置。"""
    return list(STANDARD_COMMUNITIES)
