# 2026-12-05 A｜T01 平台验收收尾与 `python -m cli` 入口迁移

- PR：未创建 · 分支 `docs/course-materials` · 提交：未提交（工作区）
- 涉及路径：`course/src/cli/deploy/`、`course/src/lib/{config,storage,kubernetes}/`、`course/deploy/control/`、`course/deploy/retail/`、`course/skills/kind-cluster/`、T01/TEAM/协作规范与代码空间说明。
- 结论：T01 平台完整验收 8/8 一次通过；Docker Desktop + WSL 重启恢复通过；`python -m cli deploy/status/scale/stop/restore` 与 `status --check` 在真实集群回归；最终按用户要求恢复停止状态（工作负载 0、数据清空、PVC/PV 与集群保留）。

## 做了什么

- 先启动 Docker Desktop 与保留的 kind 集群，核对三节点 Ready、校正后 Allocatable、PVC 与 Metrics Server；用旧入口恢复 B0，确认已知良好基线。
- 发现并修复 Docker Desktop 重启后的真实回归：虚拟机 `MemTotal` 变化导致旧 `systemReserved` 使 Allocatable 漂移。给 kind skill 新增 `correct` 命令，在同一集群上重算预算并重启 kubelet，不重建、不丢数据；补齐 SKILL.md 与 budget-correction.md。
- 建立 `course/deploy/control/{fixed,hpa,autoscaler}/params.json` 单一真源，`environment.json` 改为 `controlParams` 指针；旧入口只做参数读取与状态名迁移修补，保持可用。
- 实现共用库：`lib.config`（加载/校验/sha256/params+manifest 摘要）、`lib.storage`（原子 JSON 读写）、`lib.kubernetes.Cluster`（读取/apply/exec/scale/等待/日志）；保留原读取与缩放函数。
- 实现 `cli/deploy`：环境上下文与 Lease、镜像准备、Kustomize 渲染与预检、平台安装、三种模式、部署/切换、状态与预算表、停止、恢复、scale、正式验收检查（含可选 Docker Desktop 重启检查）；输出统一 JSON、退出码与证据路径，失败返回 `error.evidence`。
- 旧入口保留为迁移期回退与单服务源码构建；`deploy`/`status`/`scale`/`stop`/`restore`/验收以新入口为准。

## 卡点与处理

- 首次 `deploy hpa` 在等待 HPA `observedGeneration` 时超时；实际 HPA 状态没有该字段。改为等待 `status.desiredReplicas` 后切换成功；失败现场保留，未放宽 HPA 阈值。
- Docker Desktop 重启后 Allocatable 恰好漂移 16KiB，旧入口严格校验失败；未放宽校验，改用 kind skill `correct` 重校，并在 `restart-desktop` 检查中自动执行该恢复步骤。
- 全量验收耗时较长，采用后台任务运行并持续读取 `check-*.json`；最终 `status --check` 8/8 通过（`budget`、`ownership`、`shared`、`persistence`、`hpa-catalog`、`hpa-carts`、`restart`、`restore`），结束 fixed、8 Pod Ready、业务数据为空。
- Docker Desktop + WSL 重启通过，预算重校证据为 `course/.evidence/20261205T070242Z-budget-correction`；Windows 整机重启未执行，不作为已通过项。

## 下一步（谁的什么）

- C/T03 交付真实 controller 清单与镜像后，用 `cli deploy autoscaler` 联调；在交付前该命令必须在停旧控制方之前失败并保留当前模式。
- D/T05 完成 S0 标定与参数冻结后，更新 `control/*/params.json` 并重跑受影响对照。
- 16GB 宿主机复现与 Windows 整机重启另安排实机验证；本次只证明 32GB 宿主机与 Docker Desktop 重启恢复。
- 旧入口在 B/D 的 `scripts/` 全部迁移完成后删除；在此之前不新增旧入口功能。

## 引用

- 任务：[T01](../tasks/T01_实验平台需求.md)。
- 部署入口：[本地商城部署与运行说明](../../deploy/retail/README.md)。
- 集群预算：[kind 集群 skill](../../skills/kind-cluster/SKILL.md)。
- 验收证据：`course/.evidence/retail/20261205T064235095833Z-status-check`、`20261205T070133388890Z-status-check`、`20261205T071525654580Z-stop`。
