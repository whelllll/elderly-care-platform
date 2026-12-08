# 颐养通前端壳（成员4）

社区居家养老智慧服务平台的前端公共框架与 M2/M4 页面原型。当前为**零依赖静态 Mock 版**，用于先统一布局、视觉和页面结构；正式联调时替换为真实测试库接口。

## 运行

```bash
cd frontend
python3 -m http.server 8080
```

打开：

```text
http://localhost:8080/index.html
```

演示登录：任意非空账号 + 任意非空密码（Mock 环境，不代表正式账号）。

## 页面

| 页面 | 文件 | 说明 |
|---|---|---|
| 登录 | `index.html` | 统一入口，左侧品牌区 + 右侧登录卡 |
| 首页 | `dashboard.html` | 指标卡、近期订单、健康预警、快捷操作 |
| 服务订单（M2） | `orders.html` | 筛选、列表、派单弹窗、新建订单弹窗 |
| 健康监测（M4） | `health.html` | 事件/体征/设备三 Tab，登记事件弹窗 |
| 老人服务（M1） | `elders.html` | 占位页：档案/评估/计划，成员1接入 |
| 护工排班（M3） | `caregivers.html` | 占位页：护工/资质/排班/工时，成员3接入 |
| 补贴与质量（M5） | `subsidy.html` | 占位页：申报/审核/整改，成员5接入 |
| 用户与角色 | `system.html` | 占位页：账号/角色/机构，成员4/2接入 |

M1/M3/M5/系统管理目前为占位页，由对应成员在 `frontend/` 同一工程中继续开发；接口契约模板见 `docs/接口契约模板.md`。

## 目录

```text
frontend/
├── index.html
├── dashboard.html
├── orders.html
├── health.html
└── assets/
    ├── css/app.css
    └── js/
        ├── app.js      # 登录态、侧边栏、顶部栏、Toast、状态标签
        └── mock.js     # 演示数据（不接数据库）
```

## 约定

- 不引入前端构建链，直接静态部署，便于五个人并行加页面；
- 公共布局/菜单/登录/样式由成员4维护，模块页面只加自己的内容；
- 正式联调必须替换 `mock.js` 数据，不能把 Mock 当最终数据；
- 订单派单备注必须调用 M2 接口，最终写入 `dispatch_record.remark`，不能只写订单备注；
- 健康事件必须调用 `sp_raise_emergency`，前端不自行计算 `response_deadline`；
- 统一使用独立测试库，不连接/写入正式 Data 库。

## 后续接入顺序

1. 成员2 提供 M2 订单列表、详情、创建、派单、接单、开始、完成接口；
2. 成员1/3/5 提供各自模块列表、详情、核心操作接口；
3. 成员4 把 `mock.js` 替换为 `api.js`，统一分页、错误码、登录态；
4. 逐页联调并回读数据库验证；
5. 最后补 P1 页面（评估、计划、排班日历、补贴审核、整改追溯）。

## 预览截图

- `docs/screenshots/01-登录页.png`
- `docs/screenshots/02-首页.png`
- `docs/screenshots/03-服务订单.png`
- `docs/screenshots/04-健康监测.png`

> 截图使用的是 Mock 数据；正式联调后需替换为独立测试库真实数据。


## 公共 api.js

`assets/js/api.js` 提供：

- `Api.login(username, password)` → `POST /api/common/login`
- `Api.me()` → `GET /api/common/me`
- `Api.logout()` → `POST /api/common/logout`
- `Api.get/post/patch/delete`
- `Api.page(path, {page, page_size, ...})`
- `Api.can(action)`：按 `/me.permissions` 的现有 RBAC 动作词表判断
- `Api.ApiError`：`status/code/message/details/request_id`

约定：

```text
Authorization: Bearer <opaque token>
成功：code === "SUCCESS"，返回 data
错误：code/message/details；401 清登录态并跳登录，403 只提示不跳登录
Token 存 sessionStorage，不解析 JWT
```

开发期可在页面加载前设置：

```html
<script>window.__API_BASE__ = "http://127.0.0.1:8000";</script>
```

最终同源部署时留空即可。

## 真实认证模式

默认是 Mock 演示模式：

```text
http://localhost:8090/index.html
```

真实认证联调（后端在数据库主机本机 `8000`）：

```text
http://localhost:8090/index.html?mode=real
```

真实模式流程：

```text
POST /api/common/login  → token
GET  /api/common/me     → 当前用户 + permissions
POST /api/common/logout → 撤销
```

约定：

- Token 存 `sessionStorage`，不解析 JWT；
- 普通接口 401 清认证并跳登录；
- 登录接口 401 只展示错误，不跳转；
- `Api.me()` 失败时真实模式显示错误页，**不回退 Mock**；
- `apiBase` 默认 `http://127.0.0.1:8000`，可用 `?api=` 覆盖；
- 第一阶段只在数据库主机本机验证，不开放远程网络。

## 模式切换与403处理

### 模式

| 模式 | 入口 | 认证 | 数据 |
|---|---|---|---|
| Mock | `index.html` | sessionStorage 演示用户 | Mock 数据 |
| Real | `index.html?mode=real` | `/api/common/login` + `/me` | 逐步替换真实接口 |

规则：

- 默认 Mock，避免后端未启动时打不开页面；
- `?mode=real` 或 `?mode=mock` 会持久化到 `sessionStorage`，跨页面保持；
- 切换 real/mock 或切换 `api` 地址时，自动清空 `yhy_access_token` / `yhy_current_user`，避免两种身份状态混用；
- Real 模式认证失败显示错误页，不回退 Mock；
- Mock 模式不调用真实认证接口。

### 403 页面级提示

`Api` 遇到 403 抛出 `ApiError`；页面调用：

```js
try {
  await Api.get("/api/m4/...");
} catch (err) {
  App.handleError(err);
}
```

`App.handleError` 统一处理：

- 401：由 `api.js` 清认证并跳登录，页面不再重复提示；
- 403：在内容区顶部显示“权限不足”提示条 + Toast，不跳登录；
- 422：参数错误 Toast；
- 409：业务状态冲突 Toast；
- 其他：通用错误 Toast。

接入真实业务页面时，所有 API 调用统一走这个错误处理，不各自写一套。

## M4 健康监测页面

`health.html` 当前支持：

- 老人选择器；
- 应急事件：状态/等级筛选、分页、详情、接单、闭环；
- 体征记录：指标/异常筛选、分页、人工录入；
- 设备管理：状态/在用筛选、分页、Mock 绑定；
- 真实模式调用 `/api/m4/*`，失败使用公共 `App.handleError`，不回退 Mock；
- Mock 模式使用 `MOCK` 数据，可完整演示登记、接单、闭环和体征录入。

仍未完成：

- 真实设备绑定/解绑接口；
- 事件处置时间线/操作日志；
- 趋势图与导出；
- M4 后端 HTTP Router（等待公共 Runtime 接入）。
