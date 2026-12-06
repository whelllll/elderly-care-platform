# PR #13 认证契约只读审查

审查对象：https://github.com/whelllll/elderly-care-platform/pull/13 （OPEN）。实际head为 `0d3f44506a24753667f2735098713e882b85e20a`，分支 `feat/member4-frontend-shell`；审查末再次核对未变化。后端对照 `37187f2f400bd34c4c78614c9de03b4031856b71`。

本任务只读，不修改成员4分支、不执行浏览器或真实数据库联调。结论：主要认证契约匹配；以下两项P1建议阻塞PR #13合并，均为静态源码发现，未执行漏洞利用。

## P1：首次覆盖API地址保留旧Token

- 文件行号：`frontend/assets/js/config.js:8-9,18-23,30`；`api.js:73-74,83`；`frontend/README.md:150`。
- 差异：README声明切换API地址清空认证；实现却只有previousApi非空且变化时才清理。从默认127.0.0.1地址登录后，首次显式设置新 `?api=` 时，存储中的yhy_api_base可能尚为空，旧Token被保留，并由api.js附加到新地址请求。
- 影响：旧服务Token可能发送给新服务；若地址来自不可信链接且对方允许相应CORS请求，存在令牌泄露风险。
- 最小建议：比较旧、新**有效API地址**，覆盖从隐式默认值到显式地址的变化；真实模式API override应有允许来源或明确开发边界。
- 是否阻塞：建议阻塞，由成员4修复；成员2未修改该分支。

## P1：real_name直接拼入innerHTML

- 文件行号：`frontend/assets/js/app.js:123-134`，尤其124、127-134；同类输出 `app.js:57,193-196`。后端来源 `backend/modules/common.py:177-187`。
- 差异：前端正确读取可空real_name，但把姓名及同段角色/机构名作为HTML模板插入，而不是文本。
- 影响：若数据库身份字段含HTML/事件处理器，会被当作标记解释；脚本执行后可读取同源sessionStorage的Token。只查当前用户不使字符串自动成为可信HTML。
- 最小建议：模板保留静态结构，姓名、角色、机构和错误消息使用textContent或等价上下文安全输出；不要仅依靠后端过滤姓名。
- 是否阻塞：建议阻塞，由成员4修复。当前错误文案固定降低部分错误输出触发面，但不能作为前端信任任意字符串的依据。

## 逐项契约对照

| 项目 | 前端位置与实现 | 公共后端 | 判断 |
|---|---|---|---|
| login成功 | api.js:95-113,138-145，读取payload.data.token，再请求me | common.py:143-147，token/token_type/expires_in | 匹配；兼容access_token的额外路径不影响当前契约 |
| login错误 | api.js:100-103，登录401不跳转；app.js:172-174显示错误 | 认证失败统一401，模型错误422 | 匹配 |
| me来源 | app.js:159-161；api.js:148-152缓存me结果 | common.py:168-187认证身份 | 匹配，不依赖登录响应推断角色 |
| real_name | app.js:124优先姓名，空值回退username | 可空，按当前actor受控查询 | 字段匹配；HTML输出问题见上 |
| permissions | api.js:164-166要求数组，用includes判断 | 平铺字符串数组 | 匹配 |
| Token | api.js:73-74原样作为Bearer，无JWT解码 | 不透明Token | 匹配 |
| sessionStorage | api.js:22-39读写/清除Token与身份 | 符合既有前端约定 | 匹配；不消除XSS风险 |
| logout | api.js:155-161 POST空对象，finally清认证；app.js:82-91真实模式调用 | 有效撤销；无效/过期/撤销/缺失统一成功 | 匹配，不要求先resolve |
| 普通401 | api.js:104-106清认证并跳登录 | 需认证接口401 | 匹配 |
| 403 | api.js:109-110抛ApiError；app.js:63-66横幅/Toast，不跳登录 | ACCESS_DENIED | 匹配；输出仍需安全文本 |
| 422 | app.js:68提示参数错误，details供调用方 | VALIDATION_ERROR，只给error_count | 匹配，不依赖字段原值 |
| 真实认证失败 | app.js:159-174,181-198显示失败并阻止初始化 | 401/500/503按实际失败 | 没有catch后改用Mock身份 |

## Mock与真实验收边界

`dashboard.html:97-100`仍读取MOCK.orders；`orders.html:19,132-134,166`仍是Mock页面；`frontend/README.md:143-144`说明业务接口逐步替换。因此“真实认证失败不回退Mock”和“认证成功后的部分页面仍用Mock业务数据”须分开记录。

这不阻塞单独认证壳交付，但不能将PR #13记为M2/M4真实数据库联调完成。真实模式仍为Mock的页面应保持明显标识。

## 给成员4的验证方案（本次未执行）

1. 默认API登录后首次切换?api=，确认旧Token/身份先被清理，旧Token不发往新地址。
2. 姓名包含HTML时只显示文本、不生成可执行DOM；null回退username。
3. login失败401不跳转；普通401清认证；403不退出登录；422不依赖敏感输入明细。
4. logout有效/无效/缺失/已注销均可清本地状态并回登录页。
5. 真实login/me网络失败、401、500、503均不生成mock-token或Mock身份。
6. Mock业务页面不记为真实数据验收。

## 实际命令与验证状态

```powershell
gh pr view 13 --repo whelllll/elderly-care-platform --json number,url,state,headRefName,headRefOid,baseRefName,files,commits
gh pr diff 13 --repo whelllll/elderly-care-platform --color never
gh api "repos/whelllll/elderly-care-platform/contents/<file>?ref=0d3f44506a24753667f2735098713e882b85e20a" --jq .content
gh pr view 13 --repo whelllll/elderly-care-platform --json headRefOid,state
```

逐行检查api.js、config.js、app.js、README、dashboard.html、orders.html及PR diff，并对照公共认证/错误/响应源码。测试命令未执行，无新增测试通过数；浏览器和真实数据库验收未执行。审查建议未修改成员4源码。
