# 2026-12-19 D｜S0 参考值探测（本机 Pod 承载量）与 observe 零长首 tick 修复

- PR：[#28](https://github.com/Jiadezhende/retail-demo-store/pull/28) · 分支 `fix/observation-zero-length-first-tick` · 提交 `c30cab6`、`f1e2542`（已 rebase 到含 PR #27 的 master `9bcdeb6`）
- 涉及 `course/src/experiments/{observation.py,test_observation.py}`；探测证据在工作区 `course/.evidence/s0-probe-1219/`（探测 A/B）与 `course/.evidence/s0-probe-1219b/`（PR #27 后复测 C），含 `SUMMARY.md`、`plan-*.json`、`records-*/`（均不入库）。
- 说明：A 要求"最终实验在 D 机器上跑，参考值在本机测"，C 无法启动集群；本记录是 D 在本机做的 S0 参考值探测（探索性数据，不是正式 S0 采集；S0 方法与参数冻结仍属 C）。

## 探测方法与结果

- 环境：探测 A/B 在 master `7018e9e`（+本 PR 的容错），探测 C 在 `9bcdeb6`（含 PR #27 压测并发修复）+本 PR；fixed，catalog/carts 各 1 副本，起始 `cli restore` 清空业务数据；`observe` + `cli load run`（`batch.capture`，只经 CLI），mix 70/20/10，15s 窗，`maxConcurrency=64`。
- **探测 A（1→4→8→12→16→24→32 rps，各 30s）**：15 个窗口全有效，**全程 0 错误/超时、issued=target、unissued=0**。
  - ≤24 rps：延迟平稳（browse P95 13–58ms、cart 44–108ms、checkout 180–472ms）；对应 catalog ≈ 63–71 QPS、carts ≈ 34–40 QPS。
  - 32 rps：0 错误但延迟抬升（browse P95 136→551ms、cart 221→542ms、checkout 524–607ms）；对应 catalog ≈ 79–82 QPS、carts ≈ 39–44 QPS。
  - CPU/内存远未饱和：32 rps 时 catalog ~54–59m / requests 256m，carts ~90–116m / 256m；catalog 10Mi→17Mi，carts 264→311Mi；节点 worker ~0.52/2 核；无重启/无异常事件。
- **探测 B（40→48→56→64 rps，各 30s，旧执行器）**：`unissued` 大量出现（40 rps 目标：2 窗共 1200 arrivals 仅发出 574，窗口提前到 9.6s/8.3s 结束），延迟到秒级（browse p50 600–1300ms、checkout p50 2.5–4s），仍 0 超时/错误；此时 Pod/节点 CPU 仍低（checkout ~180–205m、worker ~0.48–0.59 核）。**该轮“窗口提前结束/发不出去”含旧执行器缺陷，已被探测 C 取代。**
- **探测 C（PR #27 后，同 40→48→56→64 rps 各 30s）**：执行器持续按计划发压到窗口结束（每窗 ~17s）；仍被吞吐上限压住：40/48/56/64 目标分别发出 552/537、558/569、567/538、564/567（有效 **31.4–34.0 rps**，`unissued` 48–396），全程 4482 成功、**0 错误/超时**。
  - 延迟：browse p50 1.13–1.33s、p95 1.31–1.96s；cart p50 1.50–2.02s；checkout p50 4.16–5.37s、p95 5.3–6.1s（p99 ≤6.2s < 8s timeout）。
  - 服务负载/资源：catalog 88–97 QPS、CPU 65–75m；carts 41–51 QPS、CPU 75–198m；checkout CPU 183–214m、ui 115–266m；worker 节点 423–962m（/2000m）。carts 内存 278–295Mi（limit 512Mi），catalog 16–18Mi；0 重启、0 Pending、无事件。
  - 结论：**40+ 目标并未提高有效吞吐，系统上限约 32–34 rps 总流量**；拐点在服务侧（catalog ~80–90 QPS 后 browse p50 从 ~41ms 跳到 >1s），CPU/内存/DNS（实测 0.16–0.7ms/次）都不是瓶颈，具体内部排队原因未进一步定位（非 S0 必要）。

## 结论（供 C 做 S0 方法与参数冻结）

1. 单副本、统一 mix 下本机可持续区间：**≤24 rps 延迟平稳；32 rps 零错误但 P95 抬升；≥40 rps 目标时有效吞吐停在 ~32–34 rps、延迟到秒级**。单 Pod 承载量参考：**健康区间 catalog ≈ 60–70 QPS、carts ≈ 35–40 QPS；上限约 catalog 80–90 QPS、carts 40–50 QPS**（超过即排队劣化；CPU 口径余量更大）。
2. **当前占位参数与 `s0-unified.json` 档位不匹配**：占位 `qpsPerPod` 50/30、`s0-unified` 最高 16 rps 时 demand 仅 ~1（catalog 41/50、carts 19/30）→ 正式 B2 不会扩容、也不会预算冲突。预算侧剩余（quota 3000m/4608Mi，已用 1274m/2880Mi；目标规格 catalog 256m/256Mi、carts 256m/512Mi）最多约 6 个目标副本，需求总和 ≥7 才冲突；按 50/30 需 ~64+ rps（超过本机实测上限）。
3. 建议 C 一起定 `qpsPerPod` 与负载档位（本机实测上限 ~32 rps）：
   - 沿用 `s0-unified` 1→6→16 rps：参考取 catalog ≈12–13、carts ≈6–7（6 rps 时 2+2 扩容；16 rps 时 4+4 触发预算冲突）。
   - 或把正式档位抬到 1→16→32 rps：参考取 catalog ≈25–28、carts ≈13–15（16 rps 时 2+2；32 rps 时 4+4 冲突；32 rps 仍零错误，但延迟已明显抬升，需在方法里定义业务质量要求）。

## 附带修复：observe 零长度首 tick

- 现象：`observe` 首 tick 在 Windows 时钟粒度下可能 `start == end`；`observation.interval` 原判 `start >= end` 非法 → `samples()` 抛错 → `_wait_baseline` 30s 后 `observe_baseline_failed`（首次探测失败现场 `attempt1-zero-tick/`）。此前多次首 tick 差值 1µs–150µs 才没暴露。
- 修复：采样 tick 容忍 `start == end`（0 长区间不参与覆盖交集，仍可建基线）；`load_windows` 仍要求正时长；补 2 条回归测试。`experiments` 93 tests OK；重跑探测通过。
- 建议 B/A 评估 `sampling.py` 是否保证首 tick 正时长；当前评测层已容错。

## 下一步

- C：给 S0 方法/容量参考取值与正式档位建议（用本次数据；本机有效上限 ~32–34 rps）。
- B/A：PR #27 后执行器能持续发压，但 ≥40 rps 目标时有效吞吐仍停在 ~32–34 rps、延迟到秒级；若 S0 想选更高档位，需继续排查服务侧排队（catalog ~80–90 QPS 拐点；CPU/内存/DNS 均不是瓶颈）。
- D：等参数与档位冻结后写 `plans/modes.json`、执行正式 B0/B1/B2 与 B2 连续性观察。
