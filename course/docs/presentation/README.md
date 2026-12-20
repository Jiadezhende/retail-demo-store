# T06 演示材料与交付索引

- 版本 / 日期：**v1.6.3**（镜像 `sha256:d479627f…`）/ 2026-12-20；PPT **17 页**（在“15 页左右”内含 A、C 整理的材料）；讲稿在每页备注，按 8 分钟排练（约 8:20，可略过第 14 页或压缩第 8/9 页）。
- 本目录：
  - `T06-presentation.pptx` / `T06-presentation.pdf`：答辩 PPT（15 页后按组员材料扩为 17 页）+ PDF 备份。
  - `演示脚本.md`：8 分钟节奏、live 演示命令与可见现象、备选方案。
  - `assets/figs/`：**组员材料图**（`a_quota/cluster/cli/handoff/services/autoscaler`=A 图 1–7 选取；`c_cycle/pipeline/waterfill/replay`=C 图 1–4）+ **本组实测图**（`s0_capacity`、`e01_latency/replicas/conflict/failures`）。
  - `assets/demo-live.json`（演示短计划，仅演示用）、`assets/demo/`：**录屏 `demo-recording.mp4`（4:53 · 1920×1080 · 6.7 MB · 1.5× 加速，已裁掉开头 1.3 s 桌面画面）**、封面 `demo-cover.png`、live 实测 `transcript.md` / `demo-summary.json`。
- 说明：A、C 的原始材料在工作区 `ppt制作材料/*.zip`（未入库）；PPT 采用其配图并标注来源（图注/署名：A 资料、C 资料）。
- 录屏说明：`demo-recording.mp4` 为 2026-12-20 13:40 真实运行（`cli check/status/observe/load run demo-live.json`，全屏演示面板捕获；短计划仅演示，**不是正式 E01 数据**）；已裁掉开头桌面并做 1.5× 加速（画面内计时为真实耗时）；章节与两次 live 实测见 `演示脚本.md` 第二、五节。

## 页面结构（17 页）

1 封面 · 2 背景与研究问题 · **3 平台与资源预算（A）** · **4 商城服务、自研 CLI 与控制权交接（A）** · 5 分工与贡献 · 6 观测与压测（B） · **7 B2 vs B1 与一个决策周期（C）** · **8 决策四步（C）** · **9 16 rps 共享预算分配（C）** · 10 S0 参数标定（C 方法 + D 实测） · 11 正式对照设计 E01 · 12 结果总览 · 13 B2 实际时间线 · **14 预期 vs 实际** · 15 连续性与可用性 · 16 关键工程问题与修复 · 17 讨论、结论与演示。

## 对照组员材料补充/更正的内容

- **A（平台/CLI）**：资源预算两命名空间（retail-dev 3000m/4608Mi、retail-control 200m/256Mi）；两 worker 3600m/5176Mi 与校正后节点分配；副本组合表（16 组合 12 可行、内存为约束、最大 6 副本：4+2 或 3+3）；两阶段部署与容量校正；5 服务与存储、Service/连接复用；自研 CLI 分层与包依赖（experiments→cli、autoscaler 经 adapters）；只读/租约边界；三模式与 B1→B2 控制权交接及失败保护。
- **C（策略/S0）**：B2 与 B1 对比表；15s 决策周期（观察→纯函数决策→只改 scale→JSONL 记录）；**决策四步**（需求 = max(QPS/qpsPerPod, CPU/(requests×60%)) ±10%；缩容取 60s 窗口最大推荐、扩容立即；预算分配按压力 raw/已分副本水填；每轮缩≤1/扩≤2 且只用当前空闲资源）；16 rps 峰值水填算例（需求 4+3、内存 2496Mi、fairShare 3+3、catalog 缺 1 quota-memory）；安全/异常规则（缺失过期保持、部分无效禁缩、让位占用、写失败 /readyz）；决策 JSON 示例；S0 候选（50/30、13/7、10/6）与回放假设；B2 预期行为（需求合计 7、冲突 4–8 周期、recover 75–90 s）。
- **状态更新**（C 材料写作时点为冻结/正式实验前，PPT 按当前事实更新）：参数已冻结为 10/6（`cccd74a`，非 PROVISIONAL）；集群验证已完成（E01，B2 前两次被拒→修复→48/48）；全仓离线 485 项 + 集成离线 71 项通过（C 材料记 85 项控制器测试/480 项全仓）。
- **E01 实跑与回放差异**（第 14 页）：实跑 fairShare 多为 4+2（node-memory 可行组合）、carts 缺 1–2、11 冲突周期（含 2 早期）、recover≈100s；回放预测 3+3、catalog 缺 1、4–8 周期、75–90s。差异来自真实节点内存放置、QPS 采样时序、新 Pod 就绪过渡；早期 2 周期来自新旧 Pod 计数器并入瞬时高估（演示也复现）。
- **B**：3 类记录/字段字典/15s 窗口/QPS 口径/120s 仅在线时效/缺失≠零；HIGHLOAD01 48/48、4020/4020；PR #27。

## 数据与证据位置

| 内容 | 位置 |
| --- | --- |
| E01 正式记录（meta/result/notes + analysis 图/CSV/continuity） | `docs/experiments/20261220-t05-formal/` |
| S0 容量标定与参数冻结记录 | `docs/experiments/20261220-s0-capacity/` |
| 正式矩阵 | `src/experiments/plans/modes.json`；三组身份摘要见 `docs/experiments/20261220-t05-formal/meta.md` |
| 原始记录（工作区，不入库） | `course/.evidence/experiments/E01/`（B0/B1 成功；B2 首次失败留档）、`E01-b2/`（B2 第二次失败留档）、`E01-b2r2/`（B2 最终）、`s0-probe-1219*/`、`demo-20261220/` |

## 结论速览与限制（详见第 12–17 页与 `result.json`）

- B0、B1 均 1/1 恒定、4020/4020 成功、0 错误；B2 4020 发出/4017 成功（2 timeout+1 connectError 均在缩容瞬间）、catalog 1→4→1、carts 1→3→1、11 预算冲突周期、recover≈100s。
- 限制：B1 不扩容是负载性质而非 HPA 全面失效（HPA 功能由 T01 诊断场景证明）；S0 为单机单副本参考，E01 每组 1 次；B2 过渡窗尾部延迟更高（最大 2603ms）；未重跑完整平台集成 8 场景/16GB/Windows 重启；T02 字典冻结差状态标记；论文待合稿。
- 分工：A 平台与部署；B 观测与压测；C 容量策略；D 连续性、实验编排、综合结果与演示（成员姓名按课程要求填写）。
