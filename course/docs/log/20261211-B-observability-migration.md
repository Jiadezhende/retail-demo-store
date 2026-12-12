# 2026-12-11 B｜观测命令接入服务分层（第二阶段）

- PR：#3；分支 `feat/t02-observability-load`；在 `d4e0a5a`（合入 PR #5 服务分层）之上迁移。
- 涉及路径：`course/src/cli/commands/{query,observe,load}/`、`course/src/cli/services/{events,records,runtime,manifests,state}.py`、`course/src/cli/{__init__,__main__}.py`。
- 结论：迁移后 102 项离线测试通过（迁入 95 + 新增 records/state 覆盖 7）；未访问真实集群，集群验收留维护窗口。

## 做了什么

- `query` / `observe` / `load` 迁入 `cli/commands/`，与 deploy 平级；git mv 保留历史。
- 删除 `query/context.py`（query/observe/load 交叉依赖的根源）；只读运行环境改由 `services.runtime.Session` 统一组装（settings + build_cluster + namespace 派生 + state/records 便捷方法），行为与原 Context 一致。
- `observe/export.py` 拆分下沉：k8s 事件归一、`--since` 解析 → `services/events.py`；记录目录定位、跨实验检索、`summarize`（原 `export`）→ `services/records.py`。
- sampler 中的 Pod 生命周期迁移、控制器决策归一一并下沉 `services/events.py`（改为公开函数 `pod_lifecycle_transitions` / `controller_decisions`），sampler 只留采样编排。
- 三处重复的 Pod 就绪判定合并为 `services/state.py` 的 `pod_ready`；namespace 正则派生并入 `services/manifests.py` 的 `overlay_namespace`（与渲染结果同源，只读命令免整树渲染）。
- 对 A 的 services 文件只做新增（runtime 加 Session/utc_now/DEFAULT_EXECUTOR、manifests 加 overlay_namespace、state 加 pod_ready），不改既有逻辑；deploy 侧零改动。

## 卡点与处理

- 命令子包不得互相导入后，`DEFAULT_EXECUTOR`（压测/抓取固定执行器）与 `utc_now` 无命令层归宿：随 Session 放入 `services/runtime.py`（组装层）。
- `observe/test_observe.py` 随被测逻辑拆分为 `services/test_events.py` 与 `services/test_records.py`，另补 `services/test_state.py`；observe 剩余逻辑均依赖集群，无离线可测部分，不再保留空测试。

## 下一步（谁的什么）

- A review PR #3 后合并；集群维护窗口内用 SMOKE 档（`cli/commands/load/plans/smoke.json`）复核一次 observe + load 真机行为。

## 引用

- 第一阶段：`course/docs/log/20261210-A-cli-services.md`。
- 结构与硬约束：`course/src/README.md`（服务分层一节）；所有权：`course/docs/COLLABORATION.md`。
- 任务：`course/docs/tasks/T02_观测与压测工具需求.md`；字段口径：`course/docs/tasks/T02_字段字典.md`。
