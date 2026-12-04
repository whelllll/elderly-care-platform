# 2026-11-30 成员2 Python与SQL跨模块联合测试证据

main 3775089，本地同步提交c5e62c2；最终源码哈希见test-summary.json及pytest-full-final-command.json。执行人：成员2 / Codex本机独立验证。独立库 Codex_Persistence_Main_20261130_01，SQL Server 17.0.1000.7 / ODBC Driver 18 / Windows集成认证，未连接正式Data。

| 证据 | 含义 |
|---|---|
| pytest-full.log/xml | 本轮同步后基线222通过、0失败/错误/跳过，86.35秒 |
| pytest-joint.log/xml | 首次启动9个setup错误：URL未填写SQLAlchemy database字段，安全门禁在连接前拒绝；未改断言或跳过范围 |
| pytest-joint-final.log/xml | 修正运行参数后9项新增联合测试通过，12.32秒 |
| pytest-full-final.log/xml | 最终全量231通过、0失败/错误/跳过，70.25秒；含新增9项，不能累计为240 |
| sql-integrated.log | 成员2正式接口8项通过 |
| sql-member5.log | 成员5 T1—T14共14项通过，含三轮SQL留痕；部署行数检查不另算测试 |
| verification-summary.json | 同步版本、公开PR状态、设计材料哈希、关键部署对象源码一致性及B1预检53202记录；其中pytest字段特指基线222 |
| database-state.json | 基线测试后23表254字段、42可信外键、4启用触发器及PY夹具残留0；最终状态另见final-database-state.json |
| deployment.log / versions.json | 部署顺序、执行副本哈希与测试配置调整；B1/B2预检失败未放宽，未执行扩展包，改用原始基础种子继续接口验证 |
| test-summary.json | 各轮独立统计、最终Python源码哈希、成员5部署统计 |

原始脚本、SQL配置副本、Word提取文本及pytest临时目录保存在 C:/Users/65770/Documents/Codex/work/m2-main-20261130-01/。本目录是选定的最终证据，无正式凭据、哈希/盐、令牌、DPAPI密文或数据库备份。
