# 2026-12-19/20 T05 正式对照 E01：B0 fixed / B1 CPU-HPA / B2 autoscaler

- 实验编号：E01（B0/B1 一次矩阵运行；B2 因执行器在缩容瞬间挂起的缺陷修复后重跑，最终采用 `E01-b2r2` 归档）
- 阶段：b0、b1、b2（正式容量对照 + B2 中两目标服务连续性观察）
- 起止（UTC）：B0 `19:00:04–19:12:04`、B1 `19:14:13–19:26:12`、B2 `20:04:58–20:16:57`（2026-12-19；本地 2026-12-20 03:00–04:17）
- 执行：D（T05）；条件：A 平台部署/预算，B 观测/压测/字段字典，C 策略参数与离线回放（参数冻结 2026-12-20）
- 应用版本 / 镜像：`v1.6.3` / `sha256:d479627f0a8aeb37429f8f0c8487e1ea8362982622d1fb79fa2c02199afd1b40`
- 负载：`cli/commands/load/plans/s0-unified.json`（baseline 1 rps 120s → step 6 rps 180s → ramp 6→16 rps 240s → recover 1 rps 180s；48 窗 ×15s；mix 70/20/10；`timeoutMs=8000`；`maxConcurrency=64`）
- 控制参数：`qpsPerPod` catalog **10** / carts **6**（规划容量≈健康单 Pod 的 1/6，不是极限）；`tolerance=0.1`、`scaleUp.maxStep=2`、`scaleDown.maxStep=1`、`stabilizationSeconds=60`、`replicas 1–4`、`cpuTargetUtilization=0.6`（B2）；B1 HPA `cpuUtilization=60` 不调
- 三组部署身份（`conditions` 见 `course/src/experiments/plans/modes.json`）：
  | 组 | mode | paramsSha256 | manifestSha256 |
  | --- | --- | --- | --- |
  | B0 | fixed | `217b67d8f8124455ab18c7c0cd77c88787b49c30df2f038bb13153aa2222c6df` | `1daf9e2254573230dd63095a91d792e859d29b6817bcdeda6892e0c5104a6d50` |
  | B1 | hpa | `336c6ea22326716c0ad4fb7c2ce4b4cc058785a080bb2f2f96edcf8d547534e4` | `dd2938363c9c1a102af9b68f7a54ad8010569edf5b442b1cb083b82419a02f03` |
  | B2 | autoscaler | `76da0abaf14546fed05e893628fb93d34f1af05ed0f5efe611a85f343994ab60` | `d40fc0a24a9c81e929e3c80c3f0e5798e2ffa7fddaa4e6f8501929a39e67f7b9` |
- 原始记录（工作区，不入库）：B0 `course/.evidence/experiments/E01/B0/attempt-1/`；B1 `E01/B1/attempt-1/`；B2 `E01-b2r2/B2/attempt-1/`（`records/`、`raw/`、`manifest.json`）
- 分析产物：本目录 `analysis/`（`analyze` 生成的 summary/CSV/图 + B2 `continuity-analyze` 两个服务的 `continuity.json`）
- 跨组校验：`manifest.validate([B0,B1,B2])` 通过；`detect_drift` 为空（`loadLocation` 声明为 `deployment/checkout`；实际执行器为各组 checkout Pod，见 notes）
- 结论摘要：B0、B1 均 1/1 恒定、48/48 窗、4020/4020 成功、0 错误/超时；B2 48/48 窗、4020 发出、4017 成功、2 timeout + 1 connectError（均在缩容瞬间）、扩到 catalog 4 / carts 2–3、11 个周期预算冲突（carts 缺 1–2 副本），recover 后回 1/1；连续性窗口无 invalid，仅缩容后 1 次错误归属。
