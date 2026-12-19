# S0 容量标定与参数冻结说明（2026-12-19/20）

## 方法（本轮 A 要求"参考值在本机测"，C 无法起集群）

- 在 D 本机 kind 三节点集群（fixed、catalog/carts 各 1 副本、requests 256m，无 CPU limit；起点 `cli restore` 清空数据）用 `observe` + `cli load run` 发统一购物负载（mix 70/20/10，15s 窗，maxConcurrency 64）。
- 探测 A：1→4→8→12→16→24→32 rps（各 30s）；探测 B/C：40→48→56→64 rps（各 30s；B 为旧执行器，C 为 PR #27 后复测）。原始记录与摘要见 `course/.evidence/s0-probe-1219/`、`s0-probe-1219b/`（工作区，不入库）。
- C 用各档实测 QPS 跑真实决策代码离线回放整条 `s0-unified`，据此定 `qpsPerPod`。

## 实测容量参考

| 区间 | 总流量 | 实际服务 QPS（单副本） | P95 (browse/cart/checkout) | 错误/超时 |
| --- | --- | --- | --- | --- |
| 健康区间 | ≤24 rps | catalog 60–70、carts 35–40 | 13–58 / 44–108 / 180–472 ms | 0 |
| 延迟抬升 | 32 rps | catalog 79–82、carts 39–44 | 136–551 / 221–542 / 524–607 ms | 0 |
| 饱和上限（PR #27 后） | 目标 40–64 rps，有效 31.4–34.0 rps | catalog 88–97、carts 41–51 | p50：1.13–1.33s / 1.50–2.02s / 4.16–5.37s | 0（未触 8s 超时） |

- CPU/内存不是瓶颈：32 rps 时 catalog 54–59m、carts 90–116m（requests 256m），内存 17Mi/311Mi，worker 节点 ~0.52/2 核；DNS 实测 0.16–0.7 ms/次。拐点在服务侧排队（catalog ~80–90 QPS、carts ~40–50 QPS），内部原因未进一步定位。
- 工程上限：本机 1 副本 + 当前压测器最多维持 ~32–34 rps 有效流量；40+ rps 目标只会增加 `unissued` 与秒级延迟，不用于正式档位。

## 冻结参数与依据

- `course/deploy/control/autoscaler/params.json`：`qpsPerPod` catalog 10 / carts 6；`tolerance 0.1`、`maxStep 2/1`、`stabilizationSeconds 60`、`min/maxReplicas 1/4`、`cpuTargetUtilization 0.6`。档位沿用 `s0-unified`（1→6→16 rps）。
- 口径：10/6 是**规划容量**（约健康单 Pod 容量的 1/6），不是 Pod 极限；实测值（60–70 / 35–40）单独保留，不混用。
- C 离线回放（真实决策代码，整条 `s0-unified`）：
  - 13/7 时 16 rps 附近仅 0–1 个周期冲突（ramp 末窗口实测约 15.7 rps，叠加 10% 容差常不冲突）；
  - **10/6**：6 rps 时两服务均扩到 2；ramp 后段需求 4+3=7 > 预算 3+3=6（quota 内存约束），稳定冲突 4–8 个周期；recover 约 90s 回 1+1。
- 预算核算：quota 3000m/4608Mi（已用 1274m/2880Mi）；目标规格 catalog 256m/256Mi、carts 256m/512Mi → 可容纳目标副本约 6 个（4+2 或 3+3），需求总和 ≥7 才冲突。
- HPA：保持 `cpuUtilization=60`（154m）不调。16 rps 下实测最高 CPU catalog ~28m、carts ~83m，均低于阈值（含 10% 容差需 >169m），**B1 预期不扩容、等价 B0**；HPA 功能由 T01 `hpa-catalog`/`hpa-carts` 诊断负载验证（范围注明不属于 S0/正式实验）。若强行调低目标，仅 carts 可能响应、catalog 需 <10%（噪声大），不采用。

## 使用的数据与限制

- 探测在本机（与正式实验同一集群/机器）、fixed 单副本下测得；未覆盖多副本容量、长稳、网络抖动/宿主机负载干扰。
- 32/40+ rps 的高延迟说明不把正式档位定到 40 rps 以上；16 rps 峰值处于低延迟区（browse P95 28–38ms、cart 56–66ms、checkout 241–393ms）。
- 正式采集的 S0 后参数版本：`paramsSha256` 见正式实验记录 `20261220-t05-formal/`。
