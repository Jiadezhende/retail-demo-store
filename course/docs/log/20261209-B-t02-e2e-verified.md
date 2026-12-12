# 2026-12-09 B｜T02 观测与压测工具：真集群端到端验证与环境修复

- PR：待开 · 分支 `feat/t02-observability-load` · 提交见本记录对应 commit（前序 `e1168a2`、`aa31106`）
- 涉及路径：`course/src/cli/query/`、`course/src/cli/observe/`、`course/src/cli/load/`、`course/src/lib/metrics/`、`course/src/lib/storage/`、`course/docs/tasks/T02_*`
- 结论：离线 87/87 通过；真集群（kind 3 节点 + 商城 fixed 模式）端到端样例 SMOKE03 通过——压测 182/182 全成功，observe 捕获 2 次 scaling 事件，query 三视图数据正常

## 做了什么

- 在真实集群上跑通 T02 全命令面：`query services` / `query pods --service` / `events --since`、`observe --experiment`、`load run --plan --experiment`，与 A 的 `deploy fixed --smoke`、`scale` 联动。
- 样例实验 SMOKE03（observe 210s + load smoke 档位 + 中段 carts 1→2→1）：`load.jsonl` 8 窗口全部 valid、issued==completed==五类结果之和、订单计数随 checkout 流量增长；`events.jsonl` 归一到 podLifecycle 53 / abnormality 10 / scaling 2；`summary.json`（observe 目录级）与 `load-summary.json`（load 运行级）分立。记录位于 `course/.evidence/experiments/SMOKE03/records/`（不入库）。
- 真集群暴露并修复三个 B 侧缺陷：
  1. `cli/load/runner.py` 执行器端点误用 8080 端口，业务 Service 实际监听 80——SMOKE01 因此只有 15% 成功；改 `:80` 后 SMOKE02/03 均 100%。
  2. observe 与 load 都写 `records/summary.json`，后结束者覆盖前者；load 改写 `load-summary.json`，目录级 `summary.json` 归 observe。
  3. 平坦窗口的逐秒到达余数被堆到窗口前段（0.5rps 时 8 个到达挤在前 8 秒、窗口提前关闭）；改为平坦窗口均匀间隔铺开，ramp 窗口保留方向性分布。SMOKE03 各窗口实测 15.1–15.5s。
- 字段字典补充：`qps` 仅对伸缩目标服务（targets）抓取，非目标服务恒 `valid=false`。

## 卡点与处理

- **Docker Desktop 默认开启 containerd 镜像存储（新装实机默认开）会连环踩雷**，全队 Windows 新装环境都会遇到：
  1. m.daocloud.io 按摘要拉取多架构镜像失败（`unexpected media type application/octet-stream`），`kindest/node` 摘要拉取直接卡死到超时；
  2. `kind load docker-image` 必然失败（kind 用 `ctr import --all-platforms`，而 containerd 存储本地只有单架构内容，OCI 索引引用缺失 blob 报 `content digest ... not found`）——A 的 deploy 镜像导入全走这条路。
  - 处理：Docker 完全退出后改 `%APPDATA%\Docker\settings-store.json` 的 `UseContainerdSnapshotter=false` 再启动（运行中改会被退出时回写覆盖），`docker info` 显示 `Storage Driver: overlay2` 即恢复经典存储，两类问题同时消失。
- **Git for Windows 默认 `core.autocrlf=true` 会把工作区 YAML 转成 CRLF**，导致 `deploy` 的上游清单 sha256 校验失败（`Upstream manifest digest changed`）。处理：仓库级 `git config core.autocrlf false` 后强制重新检出。建议后续由仓库属主评估加 `.gitattributes`（`* text=auto eol=lf`），此处不越权提交。
- 宿主内存余量紧张：kind 建集群期间守卫线为空闲 2048MiB、预检线 5120MiB；关闭无关应用后通过。构建期瞬时掉内存约 3GiB。
- 上游基线核实：本仓库（aws-samples/retail-demo-store fork）无 Artillery/k6 脚本，压测按 T02 需求自研集群内 Node 执行器（与 T01 selfcheck_load.js 同形态）。

## 下一步（谁的什么）

- D：样例数据用 `SMOKE03`（`course/.evidence/experiments/SMOKE03/records/`）；口径以 `course/docs/tasks/T02_字段字典.md` 为准，入口见 `T02_使用说明.md`。
- T05：正式压测档位以 S0 标定结果替换 `cli/load/plans/smoke.json` 级别的样例档位（已备 `s0-unified.json` 骨架）。
- A/C：windows 新装环境注意上面两个环境卡点（containerd 存储、autocrlf），复现成本各约一小时。

## 引用

- 任务：`course/docs/tasks/T02_观测与压测工具需求.md`
- 口径：`course/docs/tasks/T02_字段字典.md`、`course/docs/tasks/T02_使用说明.md`
- 集群构建证据：`course/.evidence/`（kind build `result.json` passed=true；deploy 证据目录 `20261208T163902894166Z-deploy`，verification/smoke 均 passed）
