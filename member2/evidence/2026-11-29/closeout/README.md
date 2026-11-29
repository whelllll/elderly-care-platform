# 2026-11-29成员2收尾验收证据

证据来自本次已完成且经用户确认的独立数据库验收，归档没有重新执行数据库写入。

- `candidate-version.json`：功能分支、main及虚拟合并树版本。
- `overlay.json`：叠加到虚拟合并树的三个修正文件原始字节SHA256。
- `pytest-command.json`：执行命令与退出码；不包含连接URL或凭据。
- `pytest-full.xml` / `pytest-full.log`：222通过、0失败、0错误、0跳过，79.45秒。
- `test-summary.json`：逐文件统计、ACCEPT6项及真实并发14项子集。
- `sql-integrated-final.log`：M2正式8项、M5 T1—T13全部通过。
- `sql-standalone-final.log`：M2独立32项通过及20/20/20样例。
- `final-database-state.json`：测试库结构、夹具清理及过程源码核对。
- `execution-plans/`：两条复杂SQL实际计划和摘要，仅基于20/20/20小样本。
- `SHA256SUMS.txt`：本目录除清单自身之外的证据哈希；禁用Git换行转换以保留字节。

仅包含脱敏测试统计和计划，不包含真实密码、密码哈希、盐、Session令牌、DPAPI密文、数据库备份或连接凭据。计划中的库名为本轮独立测试库；没有正式Data操作。

初次失败及修正原因见[最终验收报告](../../../2026-11-29_member2_final_acceptance.md)。测试源码基于虚拟合并树和三个覆盖文件，不将222项结果归因于裸80e712c；提交归档后通过覆盖文件哈希与Git变更范围建立版本对应。
