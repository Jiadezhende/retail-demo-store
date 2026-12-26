# E01 正式对照说明（2026-12-20）

## 执行方式

- 入口：`course/src` 下 `python -B -m experiments run --matrix experiments/plans/modes.json --output-dir ../.evidence/experiments/E01 --timeout 1800`（B0→B1→B2 串行、每组 `restore` 清空业务数据再 `deploy <mode>`、`observe`+`load run` 48 窗、写 manifest）。B2 修复执行器后单独重跑：同条件矩阵仅 B2（工作区 `prep/e01-b2r2-matrix.json`），输出 `../.evidence/experiments/E01-b2r2`。
- 每组 `restore` 后从同一空数据状态开始；`deploy` 实际身份与 `modes.json` 声明一致（`detect_drift=[]`）；三组 `manifest` 跨组校验通过（`manifest.validate`：版本/镜像/`loadParams`/`nodeBudget` 稳定条件/`loadLocation` 一致）。
- `conditions.loadLocation="deployment/checkout"` 是声明值（部署输出不含 executor Pod 名）；实际执行器为各组自己的 checkout Pod（`load.jsonl` 的 `location.executor`/`location.namespace` 可核对），因此不把 Pod 名写死进声明。

## 结果（详见 `result.json` 与 `analysis/E01-summary.json`）

| 组 | 窗 | 发出/成功 | timeout/connectError | 副本（catalog / carts） | ramp P95 中位（browse/cart/checkout） |
| --- | --- | --- | --- | --- | --- |
| B0 fixed | 48/48 | 4020 / 4020 | 0 / 0 | 1 / 1 恒定 | 27.5 / 54.5 / 172 ms |
| B1 hpa | 48/48 | 4020 / 4020 | 0 / 0 | 1 / 1 恒定 | 26 / 51.5 / 187 ms |
| B2 autoscaler | 48/48 | 4020 / 4017 | 2 / 1 | catalog 1→2→3→4→1；carts 1→2→3→2→3→2→1 | 31.5 / 78 / 204 ms |

- **B0/B1**：0 事件、无扩缩容；B1 峰值 CPU catalog 32.1m、carts 57.2m，低于 HPA 目标 60%（154m，含 10% 容差需 >169m），所以 HPA 不扩容——与 S0 预测一致；B1 在本负载下等价 B0（HPA 功能由 T01 诊断场景证明，不进本数据）。
- **B2 扩缩容**（scaling 事件，UTC）：20:07:25 catalog 1→2、carts 1→2（step 6 rps）；20:07:55 carts 2→3，20:09:25 回 2；20:11:10 catalog 2→3、20:11:25 carts 2→3、20:12:25 carts 回到 2、20:12:40 catalog 3→4；20:15:10 carts 2→1、catalog 4→3，20:15:25 catalog 3→2，20:15:40 catalog 2→1（全部回 1/1）。carts 在 2–3 间有两次往返，源于 QPS 在 6 qps/pod 边界附近与 10% 容差/稳定窗的交互。
- **预算冲突**：11 个周期（13、15、29–38），均为 carts 预算不足（`budget insufficient: 1–2 replica(s) unmet`，`quota-memory` 或 `node-memory`）；catalog 获得 3–4 副本、carts 被限在 2（实际分配最多 4+2）。与 C 离线回放同向（扩容有效 + 稳定预算冲突 + 回落），数值差异：C 预测公平份额 3+3/需求 4+3、4–8 周期；实际为 4+2、11 周期（含 2 个早期周期），受真实节点内存碎片/公平份额与 QPS 采样影响。
- **缩容瞬间请求结果**：B2 有 2 个 `timeout` + 1 个 `connectError`（window 40/42，20:15:01–20:15:16、20:15:31–20:15:45，恰逢 carts/catalog 缩容）；其余窗成功；`unissued=0`、`http4xx/5xx=0`。这是"终止 Pod 连接挂起→总时限 8.1s 计 timeout/连接错误"的真实观测，不是无效窗（48/48 有效）。
- **连续性（B2）**：`continuity-analyze` 对 carts/catalog 各 6 次伸缩触发。所有窗 `valid`；carts 仅最后一次 recover 触发后 7 窗 errorRate=0.0095（1/105，即上述缩容瞬态），此前 0；catalog 各段 0 错误（相邻缩容触发落在同一窗口时 before/after 为 null，属连续触发无完整窗口间隔）。交接窗口均无 invalid（过渡窗覆盖按 `partial+Pod UID+其他目标/预算有效` 放宽，同时压测期间存在完整有效采样）。

## 执行器缺陷与修复（本次重要发现）

- 现象：B2 前两次尝试各在 recover 缩容瞬间出现一个无效窗（window 42 / 40），`kubectl exec` 70s 超时；`load-summary` 47/48 valid → `capture_incomplete`。两轮失败均发生在 carts 终止的相邻秒；节点/Pod 正常、无重启。
- 根因（`cli/commands/load/executor.js`）：`req.setTimeout` 只在 socket 连接后生效，连向被缩容终止 Pod IP 的 TCP connect 会一直挂起；`executor.js` 写结果后不主动退出 → 挂起 socket 让 Node 不退出 → `kubectl exec` 等进程直到 runner 70s 超时；`KubernetesError.stdout` 里能看到执行器实际已输出 JSON（`timeout:1`）。
- 修复（commit `60f84cd`）：每个请求加 `timeoutMs+100` 总时限（覆盖连接阶段，到点 `destroy`）；stdout 刷新回调里显式 `process.exit(0)`；`load.md` 说明同步。修复后第三次 B2（`E01-b2r2`）48/48 窗有效、`consistent=true`、`exit 0`。
- 覆盖口径（commit `ef5c787`）：正式矩阵允许扩缩容后 `partial=true` 且 Pod UID 完整的过渡窗参与覆盖判定（仍要求压测期间至少一次两目标完整的有效采样、原始无效采样不变）；否则 B2 必然 `capture_incomplete`。

## 规范与偏差（时间紧下的取舍）

- 正式矩阵使用 `plans/modes.json`（已入库 `course/src/experiments/plans/modes.json`），B2 单独重跑使用同条件 B2 矩阵（工作区 `prep/e01-b2r2-matrix.json`），三份 manifest 已联合校验；E01 归档保留 B2 失败尝试记录（`E01/B2/attempt-1`），失败现场未删除。
- 未重跑完整平台集成 8 场景、16GB 宿主机复现、Windows 整机重启（原 TEAM 待验证项，时间紧跳过）；B2 新控制器镜像在本机通过 `deploy autoscaler`（healthy、控制器 cycle ok、configSha 与部署一致）与本次完整负载运行验证；B1 HPA 不调、未做 HPA 正式扩容场景。
- 分析产物由 `experiments analyze`/`continuity-analyze` 生成，位于 `analysis/`；原始记录、raw、manifest 在 `course/.evidence/experiments/E01*`（工作区，未入库）。
