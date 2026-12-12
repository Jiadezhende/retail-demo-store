# 2026-12-11 B｜PR #3 review 修复：单次 run 边界与数据有效性口径

- PR：#3；分支 `feat/t02-observability-load`；在 `73038b3`（观测迁移）之上修复 A 的 14 条 inline 意见与总评。
- 涉及路径：`course/src/cli/commands/{query,observe,load}/`、`course/src/cli/services/{events,records,runtime}.py`、`course/src/cli/{__main__,test_cli}.py`、`course/docs/tasks/T02_{字段字典,使用说明}.md`、`course/src/README.md`、`course/docs/{TEAM,COLLABORATION}.md`。
- 结论：修复后 111 项离线测试全绿（含新增用法错误、HPA 字段、控制器决策解析、completed 核对用例）；未访问真实集群，真机复核留维护窗口。

## 做了什么

按 A 的 review 逐条修复（对应关系见 PR 回复）：

- **架构（records.py:16）**：CLI 不再感知实验编号。`observe` / `load run` 改为必填 `--records-dir`（调用方显式指定目录）；三类记录删除 `experiment` 字段，实验归属由记录所在目录表达；`query services` / `events` 加可重复 `--records-dir`，不给则不看历史记录。`services/records.py` 只留 `evidence_rel` + `summarize`；跨 run 定位/归档归 experiments 层（README §6、TEAM、COLLABORATION 同步）。
- **窗口有效性（sampler）**：首个窗口显式标记 `valid=false`、reason=`first window: no previous sample`，`window.seconds` 用实测值；任一活动 Pod 缺 metrics-server usage 记 `partial=true`、`valid=false`；`kind=budget` 同口径（任一节点 usage 为 null 即 invalid/partial，不再恒 true）。
- **抓取复用（lib/metrics）**：`request_total` 无匹配序列抛 MetricsError（缺失≠零流量）；新增 `scrape_request_totals`（并行、逐 Pod 容错）作为 query pods 与 observe 的唯一抓取实现，替换三处重复代码。
- **completed 语义（executor.js / runner / verify）**：completed 重新定义为收到响应的流程数（success+http4xx+http5xx），区分「发出」与「完成」；字典注明旧记录 completed==issued。verify 核对 completed==responded 与 issued==五类之和。
- **issuedRate / 坏窗口（runner）**：issuedRate 分母改为实测 `window.seconds`（含 drain）；执行器输出字段读取全部移入 try，缺字段记无效窗口继续，不再中断整轮。
- **events 服务层（纯转换）**：`controller_decisions` 改为吃日志文本的纯函数，日志抓取（deployment/Pod/logs）移回 sampler；`normalize_k8s_event` 补齐 HPA SuccessfulRescale 的 from(null)/to/trigger/result；无业务服务归属的 Pod 生命周期丢弃；reason 集合删 Pulled、OOMKilled→OOMKilling。
- **query 对齐字典**：`query pods` 字段改名 `requestsValid`/`requestsError`；`query services` 窗口限定在 `--records-dir` 指定目录内、每服务取最近一条 valid=true，补 `stale`/`ageSeconds`（>120s 过期）与 `cpuRequestsMilli`/`memoryRequestsMi`；不给 `--records-dir` 则 window=null。
- **用法错误 exit 2**：`events --since 10d` 与 `observe --duration -1` 在入口处校验，稳定返回 exit 2 且不产生副作用（不构造 Session、不创建目录）。
- **测试确定性**：`test_cli.py` 集群依赖用例改为 mock `ProjectSettings` 必然失败；修复 `test_load.py` 布尔比较断言；新增 completed 核对、HPA 字段、控制器决策解析、usage 错误等用例。

## 卡点与处理

- `load run` 的原始执行器输出原先写 `records/../raw/`：保持「records 同级 raw/」布局不动（README §6 注明），归档时随 run 目录一起收进 `<id>/`。
- 旧记录口径：`completed==issued` 的历史记录在字段字典与 executor 注释中标注，verify 会把旧口径记录判为不一致（核对新记录有效）。

## 下一步（谁的什么）

- A 复审 PR #3（逐条回复已给出处理结果）后合并；集群维护窗口内用 SMOKE 档复核 observe + load 真机行为（含首窗口标记与新 completed 口径）。

## 引用

- 上一阶段：`course/docs/log/20261211-B-observability-migration.md`；第一阶段：`course/docs/log/20261210-A-cli-services.md`。
- 字段口径：`course/docs/tasks/T02_字段字典.md`；使用说明：`course/docs/tasks/T02_使用说明.md`；记录边界：`course/src/README.md` 第 6 节。
