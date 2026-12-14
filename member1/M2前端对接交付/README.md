# 成员1 → 成员2：M2前端对接材料

**版本说明：本目录保留3cbb63a阶段的原始评审材料。成员2最新确认及后续代码适配见[第一阶段接口范围确认](../第一阶段接口范围确认.md)与`../phase1-m2-examples.json`。旧ZIP仍是原交付快照，不随本轮新提交覆盖。下文“当前页面”按3cbb63a阶段理解。**

日期：2026-12-04。已实际读取成员2文档提交`9915660466a5bf804539c39ad1e75ed191900bbf`。这是成员1的前端需求与评审回复，不表示公共规范已冻结、后端HTTP已实现或数据库联调通过。

## 1. 代码与材料位置

- 仓库：https://github.com/whelllll/elderly-care-platform
- 成员1本地分支：`feat/member1-v2-core`，**尚未推送，GitHub上暂时不能直接打开此分支或对应提交**。
- 首批实现：`b44c12b29edbf27c7d066c1715f4d0314652f68e`。
- 页面改版及本次核对的前端源码版本：`65cf6f811403a093c9fdace3174631ef23d0d8eb`。
- 公共壳父基准：`0b167d21dd470712b7498a3d23b9b7821eddf984`；PR #10合并安排由成员4确认。
- 实际页面：`frontend/orders.html`；业务交互/Mock内存模型/真实模式预留都在`frontend/assets/js/m2-orders.js`。
- 模块样式：`frontend/assets/css/m2.css`、`m1-business.css`；公共`app.js/mock.js/app.css`未改。
- M1契约与实现：`member1/V2接口契约.md`、`member1/api/`；该契约的M2部分是早期草案，本目录的对照说明更新了对成员2建议的回复。

本目录`mock-examples.json`提供可机器读取的当前UI对象、最小响应、所需扩展、查询参数和创建请求。**全部ID、姓名、地址、金额均为结构示例或页面合成数据，不能直接作为真实库写入参数。**

`current-ui-orders.mock.json`由`extract_mock.cjs`从实际模块初始化提取，含12条记录和源文件SHA256；`mock-examples.json`是后端候选规范的合成结构样例，两者用途不同。

执行`python member1/M2前端对接交付/package_delivery.py`可生成本地附件。包内附现有静态公共壳供运行，其归属保持原分工，不把继承文件记为成员1新增功能；不含venv、Git、环境变量或真实凭据。M1 API源码仅供审阅，运行后端仍需完整仓库中的持久层。zip作为本地转交附件，不纳入Git。

## 2. 四个核心接口对照

| 项目 | 当前成员1前端源码 | 对成员2 9915660的反馈 |
| --- | --- | --- |
| 项目选择器 | `/api/service-items?status=上架&page_size=200`，期望已解包items | 接受调整为`/api/m2/service-items`；9列足够，当前不要求项目关键词接口 |
| 订单列表 | `/api/orders`；page/page_size/keyword/status/org | 接受`/api/m2/orders`；status改为order_status；关键词和机构筛选是当前真实页面需求，不是DAO已有功能 |
| 订单详情 | `/api/orders/{实际order_id}`；期望平面展示字段 | 接受`/api/m2/orders/{order_id}`；19列可以作为第一阶段基线，所需额外字段见下表，不假设已实现 |
| 订单创建 | POST `/api/orders`，实际选择的elder_id/service_id及日期地址 | 接受POST `/api/m2/orders`；当前五个提交字段已与DAO一致，创建只返回order_id可接受，提交成功后重新查询 |

目前源码仍是原有预留路径，未在规范签认前更改成“已联调”状态。后续只需在模块边界调整URL、筛选字段和响应适配，不重写页面，不改DAO。

## 3. 列表字段：哪些必要、哪些可延期

| 页面内容 | 当前UI字段 | 建议真实来源/反馈 |
| --- | --- | --- |
| 订单显示编号 | id（Mock ORD字符串）/order_id | 不要求增加order_no列；实际可直接显示order_id，绝不从ORD字符串反解析主键 |
| 服务项目 | service / service_name | P0展示需要service_name。列表15列只有service_id；请确认在订单授权范围内联表返回名称，或另定受控项目字典策略 |
| 老人姓名 | elder / elder_name | P0展示需要elder_name。请确认由订单查询授权后的联表返回；不通过全量老人接口绕过权限补名 |
| 预约时间 | appointment / appointment_time | 现有字段满足；按约定数据库当地墙钟展示，不用toISOString暗转UTC |
| 护工 | caregiver / caregiver_name | P1，可在首轮延期；字段未提供时显示“暂未提供”，不能把“后端未返回”解释成“未派单” |
| 机构 | org / org_name | P1，同上；无该扩展时机构筛选先禁用，不能只筛当前分页却宣称全库筛选 |
| 金额 | amount / total_amount | 接受Decimal字符串，显示时格式化；创建请求不回传金额 |
| 订单状态 | status / order_status | 六种真实订单状态，不包含待审核 |
| 工时审核提示 | work_review_status | P1扩展，非订单主表字段；没有返回则不展示。不得把待审核强改通过 |

第一阶段可以先对接订单15列和详情19列，保留明确的ID/缺失提示；这不等于当前姓名、人员等展示已满足。建议优先确认elder_name/service_name两项，护工/机构/工时后续扩展。选择器的老人查询与订单历史读取有不同DataScope，不能对历史订单逐一调用M1详情来证明订单已授权范围，也不建议N+1补人名。

当前页面没有日期范围、按护工筛选和用户自选排序，不要求第一批新增。默认order_id升序可接受。当前关键词确实搜索订单显示号/老人/护工，机构为名称筛选；建议拆分：第一批只保留已确认的等值条件，未实现的关键词/机构在真实模式禁用或标“暂不支持”，不可忽略请求后假装生效。机构后续采用org_id作为业务过滤值（不是身份），仍受后端范围约束。

列表如需单行服务人员展示，建议候选规则：优先待接单/已接单记录；仅在不存在有效派单时取按dispatch_time、dispatch_id降序的最近历史记录并标历史。该规则需成员2/3/组长确认，**不是已批准实现**。必须一订单一行、COUNT按订单去重，不改变历史订单可见性规则。

## 4. 详情需求与业务含义

当前详情实际展示：订单编号、老人姓名、项目名、预约时间、机构、护工、服务地址、订单状态、金额、订单备注、工时审核状态。

成员2现有19列视图已经提供项目名、时间/预计结束、地址、金额、渠道及确认状态；缺少老人姓名、机构护工、订单remark及工时。订单remark是P0希望补充的独立主表字段；人员/工时仍可P1。当前页面**尚未实现**派单历史、改派原因和工时追溯时间线，可作为后续生命周期界面需求，不要求四个核心端点一次全部扩写。

订单备注只对应service_order.remark；后续派单reason按首次/再次规则进入dispatch_record.remark或reassign_reason，由成员2确认，不能互相替代。M2 DAO没有schedule_id输入，本页不会提交班次；显示推荐班次另评审。service_end是预约预计结束，不是check_out_time。COMPLETE的confirmed布尔值不代表现实确认凭据，本页未提供自动完成按钮或伪造签收。

## 5. 创建页现状

- 老人选择器当前预留GET `/api/elders?status=正常&page_size=200`（M1本地契约；最终M1前缀另与公共注册确认），只取elder_id/elder_name/必要时community_name。
- 服务项目选择器显式上架，使用实际service_id；价格/时长来自服务端。大于200条的选择器搜索/分页是后续交互，不把当前一页选择器称为全量。
- 请求字段只有elder_id、service_id、appointment_time、service_address、order_channel=社区代下单；当前页面面向社区管理员。
- 未来预约发送`YYYY-MM-DDTHH:mm:ss`无偏移秒级字符串，先约定墙钟含义；当前未确认部署时区，不加Z，不据聊天时区认定数据库时区。
- 地址输入采用`社区-详细地址`，现页面只做基本分隔/非空检查；与实际老人社区的严格匹配由DAO/SQL执行。选择器返回community_name后可加强前端提示，不能放宽后端校验。
- 围栏三字段本期不收集；按成员2契约可全部省略或为null。不得发送不完整的三项，未来需要时整体增加。
- remark本期表单没有输入，不发送；未来增加订单备注时单独传remark，不冒充派单Reason。
- 不发送user_id/Principal/role_code、业务金额/时长/状态/主键、审核/确认身份。当前Mock登录状态不是后端认证凭据。
- 创建201只返回order_id足够；成功后刷新列表/回读。禁用保存按钮防重复点击，但无幂等键，不自动重放超时或失败的POST；先查证是否已创建。

## 6. 公共规范候选回复

同意page/page_size及items/total/page/page_size，page_size上限200。接受候选成功`{code:"SUCCESS",message,data}`、错误`{code,message,details}`，前端不会用数字0判成功；但该规范仍须组长、成员2/4签认，不把本回复当公共冻结通知。

现有M2_REQUEST(path,options)必须返回**已解析、已解包的data**或抛Error；公共封装落地后集中处理HTTP状态和SUCCESS、解包data、401清会话/跳登录、403/409/422/503提示。不能把FastAPI默认detail或网络错误当空成功。代码里未实现公共Token传输/CORS，也没有自建另一套JWT。

保留required不存在与越权合并403的语义；不要求后端为配合页面编造404。列表空结果200，不错误跳转。金额字符串可以显示，但后续任何业务计算留在服务端，不依赖JS Number做资金核算。

## 7. 已有本地证据及边界

- `member1/evidence/v2-20261204/api-tests.txt`、api-junit.xml：M1离线HTTP与事务适配26通过，含一条TestClient弃用提示，**不属于M2 HTTP/SQL测试**。
- `member1/evidence/v2-ui-20261204/browser-results.json`：改版页面9组Mock浏览器交互通过、JS异常0；其中包含M2筛选、分页详情、弹窗和内存创建回读。不是后端已实现的9个HTTP接口。
- 同目录node-tests.txt：3项M1数据适配测试，不计为M2后端通过。
- 页面截图：01-M1档案列表、02-M1抽屉、03-M1表单、04窄屏、05-M2订单列表、06-M2内存创建后。
- 运行环境：Python3.12.6项目内venv、Playwright1.65.3、本机Edge；API实际依赖版本在member1/api/requirements-lock.txt。运行命令在V2开发交付说明.md。
- SQL Server连接、真实Session验证、真实订单写入、生命周期及统一整合验收：本批未执行，不借用成员2/5的报告作为自己的通过证据。

在仓库根目录运行：`python -m http.server 8080 --bind 127.0.0.1 --directory frontend`；Mock登录任意非空账号密码，打开orders.html。当前用户电脑预览使用18081，不要求其他成员固定该端口。API未接入时保留Mock，不提前把页面切到未部署端点。

## 8. 请成员2回复的三个决定

1. 同意第一批在订单DTO中补elder_name/service_name、详情补订单remark，还是先严格使用15/19列并允许页面降级？
2. 第一批是否暂不做keyword/org_id筛选，待定义派单选取规则后扩展？当前页面的这两个控件会按签认结果适配。
3. 提供公共请求/Session/UoW的实际可运行入口与成功/错误示例后，安排M1路由挂载和M2真实模式逐项替换；文档提交不等于这些代码已上线。
