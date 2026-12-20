# T06 演示材料与交付索引

- 版本 / 日期：**v1.6.3**（镜像 `sha256:d479627f…`）/ 2026-12-20；讲解目标 8 分钟。
- 本目录内容：
  - `T06-presentation.pptx`：15 页答辩 PPT（每页备注含讲稿）。
  - `演示脚本.md`：8 分钟讲解节奏、live 演示步骤、备选方案与现场注意事项。
  - `assets/figs/`：S0 容量图、E01 ramp 延迟对比、B2 副本时间线、需求/公平份额对照、逐窗失败（对应 PPT 第 7、9、10、11、12 页）。
  - `assets/demo-live.json`：演示用短计划（1→6→16→1 rps，约 6.5 分钟；**仅演示，不作正式数据**）。
  - `assets/demo/`：本次 live 演示的 `transcript.md` 与 `demo-summary.json`。

## 数据与证据位置

| 内容 | 位置 |
| --- | --- |
| 正式 E01 记录（meta/result/notes + 分析图/CSV/continuity） | `docs/experiments/20261220-t05-formal/`（`analysis/` 含 `analyze` 输出与 `E01-summary.json`） |
| S0 容量标定与参数冻结记录 | `docs/experiments/20261220-s0-capacity/` |
| 正式矩阵与运行配置 | `src/experiments/plans/modes.json`；三组身份摘要见 `docs/experiments/20261220-t05-formal/meta.md` |
| 原始记录（工作区，不入库） | `course/.evidence/experiments/E01/`（B0/B1 成功；`B2/attempt-1` 失败留档）、`E01-b2/`（B2 第二次失败留档）、`E01-b2r2/`（B2 最终成功）、`s0-probe-1219*/`、`demo-20261220/` |
| 运行入口 | `course/src` 下 `python -B -m cli ...`（`check/deploy/status/observe/load run/query/events/restore`）与 `python -B -m experiments run --matrix experiments/plans/modes.json ...` |

## 结论速览（详见 `docs/experiments/20261220-t05-formal/result.json`）

- **E01 三组（同负载 s0-unified 48 窗、同预算 3000m/4608Mi、同数据初态）**：B0 fixed 与 B1 CPU-HPA（60%）均恒定 1+1、4020/4020 成功、0 错误；B2 autoscaler 扩到 catalog 4 / carts 2–3，产生 **11 个预算冲突周期**（carts 缺 1–2，node/quota memory），约 100 s 回落到 1/1；B2 4020 发出/4017 成功（2 timeout + 1 connectError 均在缩容瞬间）、0 unissued。
- **为什么 B2 而不是 HPA**：16 rps 峰值 CPU 仅 catalog ~32m / carts ~57m，远低于 HPA 60% 目标 154m；B1 在本请求型负载下不触发（HPA 功能由 T01 诊断场景验证，不进正式数据）。
- **S0 容量**：健康区间 ≤24 rps 时单副本约 catalog 60–70 / carts 35–40 QPS（P95 13–58/44–108/180–472 ms）；32 rps 延迟抬升；40–64 目标有效吞吐停在 31–34 rps、延迟秒级（全程 0 错误）。`qpsPerPod` 取 10/6 ≈ 健康容量的 1/6（规划容量，不是极限）。
- **工程修复**：观察零长首 tick（ece4fb1）、压测并发检查提前（PR #27）、缩容连接挂起/执行器不退出（60f84cd）、正式矩阵过渡窗覆盖口径（ef5c787）、占位参数（cccd74a）；B2 前两次被如实拒绝并留档，修复后第三次 48/48 通过。

## 运行与演示入口

- 演示脚本：`演示脚本.md`（live 命令、可见现象、备选保存曲线、完整 E01 复核命令）。
- 复现正式 E01：`cd course/src && python -B -m experiments run --matrix experiments/plans/modes.json --output-dir ../.evidence/experiments/E01-replay --timeout 1800`（约 45–50 分钟）。
- 环境：Windows + Docker Desktop + kind 三节点（kubeconfig 在 `course/.local/kind-cluster/private/kubeconfig`，属工作区不入库）；若 `cli check` 报 allocatable 校正丢失，先执行 `kind_cluster.py correct --config course/skills/kind-cluster/assets/cluster.json`。

## 分工与已知限制

- 分工：A 平台与部署；B 观测与压测；C 容量策略；D 连续性、实验编排与综合结果、演示（成员姓名按课程要求填写）。
- 限制：B1 不扩容是负载性质而非 HPA 全面失效；S0 为单机单副本、固定 mix 的参考数据，E01 每组 1 次运行；B2 过渡窗尾部延迟更高、实际公平份额 4+2 与 C 回放 4+3/3+3 有差异；早期 2 个冲突周期来自 Pod 集合变化时 QPS 采样高估；完整平台集成 8 场景、16GB 宿主机复现、Windows 整机重启未重跑；T02 字典冻结仅差状态标记；论文待合稿。
