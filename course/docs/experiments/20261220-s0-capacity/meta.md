# 2026-12-19 S0 容量参考探测与参数冻结（本机 D 的集群）

- 实验编号：S0-1219（容量参考；非策略效果证据）+ 参数冻结 2026-12-20
- 阶段：s0
- 起止（UTC）：2026-12-19T12:35Z ~ 15:03Z（探测 A/B/C）；参数确认与冻结：2026-12-20
- 执行：D（探测与记录）；方法/容量分析：C（S0 方法与离线回放，群内确认 2026-12-20）；条件：A 平台、B 负载与观测
- 应用版本 / 镜像摘要：`v1.6.3` / `sha256:d479627f0a8aeb37429f8f0c8487e1ea8362982622d1fb79fa2c02199afd1b40`
- 节点与预算（本次实测）：3 节点（allocatable 合计 5400m CPU / 7,067,402,240 B）；业务配额 `3000m / 4608Mi`，已用约 `1274m / 2880Mi`；目标规格 catalog `256m/256Mi`、carts `256m/512Mi`（requests 256m、无 CPU limit）；可容纳目标副本约 6 个（需求总和 ≥7 才冲突）
- 控制参数：`qpsPerPod` catalog **10** / carts **6**；`tolerance=0.1`、`scaleUp.maxStep=2`、`scaleDown.maxStep=1`、`stabilizationSeconds=60`、`minReplicas=1`、`maxReplicas=4`、`cpuTargetUtilization=0.6`；HPA 保持 `cpuUtilization=60`（不调）
- 正式负载档位：沿用 `s0-unified.json` 1→6→16 rps（120/180/240/180s，15s 窗，mix 70/20/10）
- 探测条件：master `7018e9e`→`9bcdeb6` + 本分支观察容错；fixed、catalog/carts 各 1 副本、每次探测前 `cli restore`；`observe` + `cli load run`（仅经 CLI 子进程）
- 原始数据（工作区，不入库）：`course/.evidence/s0-probe-1219/`（1→32 rps 探测 A、旧执行器 40–64 rps 探测 B）、`course/.evidence/s0-probe-1219b/`（PR #27 后 40–64 rps 复测 C）；摘要见两目录 `SUMMARY.md`
- 结论摘要：健康单 Pod 容量约 catalog 60–70 QPS / carts 35–40 QPS（≤24 rps）；上限约 80–90 / 40–50 QPS；≥40 rps 目标时有效吞吐停在 ~32–34 rps 且延迟到秒级（0 错误）。10/6 为规划容量（约 1/6 健康容量），在 1→6→16 下：6 rps 双服务扩到 2；ramp 末 4+3=7 > 预算 3+3=6 稳定冲突；recover ~90s 回 1+1。HPA 60% 下 16 rps 最高 CPU ~83m < 154m，B1 预期不扩容。
