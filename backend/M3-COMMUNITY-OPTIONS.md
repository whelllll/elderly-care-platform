# M3 标准社区目录接口（2026-12-18）

## 接口

| 项 | 内容 |
| --- | --- |
| 方法 / 路径 | `GET /api/m3/community-options` |
| 模块 | M3 护工排班（由公共 FastAPI 应用以 `/m3` 前缀挂载） |
| 认证 | 必填：公共不透明 Bearer Token（`Authorization: Bearer <token>`） |
| 授权 | `caregiver:read`；`ORG_MANAGER`、`COMMUNITY_ADMIN`、`CAREGIVER`、街道/民政等具备该读权限的角色可读，`ELDER`/`FAMILY` 拒绝 |
| 请求参数 | 无路径参数、无查询参数、无请求体；客户端传入的其他 query 不参与目录过滤 |
| 数据来源 | 服务端只读配置 `m3_backend/community_catalog.py`，五类项目已确认标准社区；不读取 `caregiver` / `elder_profile` / `service_org` 业务表，不从历史记录反推 |
| 写入 | 不提供。目录变更须改服务端配置并由后端重新部署，前端和接口均不接受社区新增 |
| OpenAPI | 端点可用但不列入 OpenAPI（已通过的 M3 交付回归固定 M3 操作数为 18）；契约以本文档和契约测试为准 |

## 成功返回（200）

统一响应封装：

```json
{
  "code": "SUCCESS",
  "message": "成功",
  "data": {
    "communities": ["阳光社区", "幸福社区", "康宁社区", "春晖社区", "怡康社区"]
  }
}
```

- `communities`：`string[]`，标准社区名称；非空、去重、按固定顺序返回；每个名称为去除首尾空格的非空字符串，长度不超过 200 UTF-16 码元。
- 只返回社区名称；不返回机构 ID、护工、老人、电话、地址或任何个人信息。
- 目录为空不得伪造默认值；当前配置非空，若将来配置为空则原样返回空数组，由前端给出明确提示。
- 返回列表是配置副本，单次响应内的修改不会影响服务端目录。

## 错误语义

| HTTP | 场景 | 响应 `code` | 前端行为 |
| --- | --- | --- | --- |
| 401 | 未登录 / 会话失效 | `AUTHENTICATION_REQUIRED` | 公共 Api 清理认证态并跳转登录；provider 抛出，标准社区校验不吞掉 401 |
| 403 | 角色无 `caregiver:read` | `ACCESS_DENIED` | 新增/编辑护工被阻止；编辑时原社区只读保留 |
| 422 | 非空查询参数校验错误不适用；本接口无业务参数 | `VALIDATION_ERROR` | 不应出现 |
| 503 | 后端 Runtime 未就绪 | `SERVICE_UNAVAILABLE` | 目录不可用，禁止保存新护工；编辑仅保留原社区只读 |
| 5xx | 未处理异常 | 公共脱敏错误码 | 目录不可用，禁止新增 |

401/403/503/空目录/格式异常均由前端 `b7b319f` 的 `m3-bootstrap.js` 统一转成 `communityError`；不会回退到护工历史社区或 Mock 数据。

## 前端接入

- 新增 `frontend/assets/js/m3-community-provider.js`，在 `caregivers.html` 中于 `m3-bootstrap.js` 之前加载。
- 提供器调用 `window.Api.get('/api/m3/community-options')`，公共 `Api` 已完成响应解包；401 交给公共会话处理。
- `frontend/assets/js/m3-bootstrap.js` 在模块加载时读取该提供器，并复用其返回值构造 `{communities, communityError}`。
- 提供器缺失或公共 Api 未加载时，`b7b319f` 的原有保护逻辑保持生效：新增被禁用、编辑时原社区只读。

## 数据来源与边界

- 来源是服务端只读配置 `m3_backend/community_catalog.py`：项目已确认的种子社区枚举，见 `member1/03_member1_test_data.sql` 的 `community_name` 五类取值（阳光社区、幸福社区、康宁社区、春晖社区、怡康社区）。
- 不读取 `caregiver`、`elder_profile`、`service_org` 或其他业务表，不从历史护工服务区、老人社区或机构覆盖文本反推目录；不提供写接口。
- 权限复用 `caregiver:read`，`ORG_MANAGER` / `COMMUNITY_ADMIN` / `CAREGIVER` / 监督角色可读；新增护工仍由 `caregiver:write` 控制。
- 源配置变更需走代码评审和本接口文档同步，目录为空时接口返回空数组，前端禁止保存，后端不伪造默认值。

## 回归与测试

- 后端契约：`tests/api/contract/test_m3_community_options.py`（成功、401、403、目录副本、无 repository 读取）。
- 前端绑定：`frontend/tests/m3-community-provider.cjs`（真实 `Api.get` 路径、200/403、目录与护工历史隔离）。
- 前端 b7b319f 浏览器替身测试：`frontend/tests/m3-community-browser.cjs`（保留原样，provider 缺失场景仍由该测试覆盖）。
- 未修改 `tests/api/contract/test_m3_writes.py`、`test_m3_delivery.py` 等已通过的 M3 写接口与回归测试。
