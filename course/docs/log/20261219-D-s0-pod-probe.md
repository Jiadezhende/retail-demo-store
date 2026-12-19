# 2026-12-19 D｜S0 参考值探测（本机 Pod 承载量）与 observe 零长首 tick 修复

- PR：[#28](https://github.com/Jiadezhende/retail-demo-store/pull/28) · 分支 `fix/observation-zero-length-first-tick` · 提交 `963affd`
- 涉及 `course/src/experiments/{observation.py,test_observation.py}`；探测证据在工作区 `course/.evidence/s0-probe-1219/`（`SUMMARY.md`、`plan-a/b.json`、`records-a/b/`，不入库）。
- 说明：A 要求"最终实验在 D 机器上跑，参考值在本机测"，C 无法启动集群；本记录是 D 在本机做的 S0 参考值探测（探索性数据，不是正式 S0 采集；S0 方法与参数冻结仍属 C）。

## 探测方法与结果

- 环境：master `7018e9e`（+本 PR 的容错），fixed，catalog/carts 各 1 副本，起始 `cli restore` 清空业务数据；`observe` + `cli load run`（`batch.capture`，只经 CLI），mix 70/20/10，15s 窗，`maxConcurrency=64`。
- **探测 A（1→4→8→12→16→24→32 rps，各 30s）**：15 个窗口全有效，**全程 0 错误/超时、issued=target、unissued=0**。
  - ≤24 rps：延迟平稳（browse P95 13–58ms、cart 44–108ms、checkout 180–472ms）；对应 catalog ≈ 63–71 QPS、carts ≈ 34–40 QPS。
  - 32 rps：0 错误但延迟抬升（browse P95 136→551ms、cart 221→542ms、checkout 524–607ms）；对应 catalog ≈ 79–82 QPS、carts ≈ 39–44 QPS。
  - CPU/内存远未饱和：32 rps 时 catalog ~54–59m / requests 256m，carts ~90–116m / 256m；catalog 10Mi→17Mi，carts 264→311Mi；节点 worker ~0.52/2 核；无重启/无异常事件。
- **探测 B（40→48→56→64 rps，各 30s）**：`unissued` 大量出现（40 rps 目标：2 窗共 1200 arrivals 仅发出 574，窗口提前到 9.6s/8.3s 结束），延迟到秒级（browse p50 600–1300ms、checkout p50 2.5–4s），仍 0 超时/错误；此时 Pod/节点 CPU 仍低（checkout ~180–205m、worker ~0.48–0.59 核）。**40+ rps 不可用，先撞到压测执行器/连接路径而非 Pod CPU。**

## 结论（供 C 做 S0 方法与参数冻结）

1. 单副本、统一 mix 下本机可持续区间：**≤24 rps 延迟平稳；32 rps 仍零错误但延迟抬升；40 rps 以上发压端顶不住**。对应单 Pod 参考量级：catalog ≈ 60–80 QPS、carts ≈ 30–44 QPS（CPU 口径余量更大）。
2. **当前占位参数与 `s0-unified.json` 档位不匹配**：占位 `qpsPerPod` 50/30、`s0-unified` 最高 16 rps 时 demand 仅 ~1（catalog 41/50、carts 19/30）→ 正式 B2 不会扩容、也不会预算冲突。预算侧剩余（quota 3000m/4608Mi，已用 1274m/2880Mi；目标规格 catalog 256m/256Mi、carts 256m/512Mi）最多约 6 个目标副本，需求总和 ≥7 才冲突；按 50/30 需 ~64+ rps（当前发不出去）。
3. 建议 C 一起定 `qpsPerPod` 与负载档位：若沿用 1→6→16 rps，qpsPerPod 参考取 catalog ≈12–13、carts ≈6–7（16 rps 时需求 4+4 触发预算冲突，6 rps 时 2+2 可见扩容）；若按实测容量取（50/30 或 65/35），则档位需抬到 24–32 rps 以上才见扩缩，且 40+ rps 需 B 先改执行器/发压方式。

## 附带修复：observe 零长度首 tick

- 现象：`observe` 首 tick 在 Windows 时钟粒度下可能 `start == end`；`observation.interval` 原判 `start >= end` 非法 → `samples()` 抛错 → `_wait_baseline` 30s 后 `observe_baseline_failed`（首次探测失败现场 `attempt1-zero-tick/`）。此前多次首 tick 差值 1µs–150µs 才没暴露。
- 修复：采样 tick 容忍 `start == end`（0 长区间不参与覆盖交集，仍可建基线）；`load_windows` 仍要求正时长；补 2 条回归测试。`experiments` 93 tests OK；重跑探测通过。
- 建议 B/A 评估 `sampling.py` 是否保证首 tick 正时长；当前评测层已容错。

## 下一步

- C：给 S0 方法/容量参考取值与正式档位建议（用本次数据）；B：若正式负载需 >32 rps，先改善执行器并发/连接路径。
- D：等参数与档位冻结后写 `plans/modes.json`、执行正式 B0/B1/B2 与 B2 连续性观察。
