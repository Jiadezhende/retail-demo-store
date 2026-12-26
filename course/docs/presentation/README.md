# T06 演示材料与交付索引

- 版本 / 日期：**v1.6.3**（镜像 `sha256:d479627f…`）/ 2026-12-20；PPT **18 页**（v3：在 v2 改版基础上精确化第 11/14/15 页口径；页序、8:20 节奏与 B 资料补充不变；含 A、C 整理的材料）；讲稿在每页备注，按 8 分钟排练（约 8:20，可略过第 15 页或压缩第 9/10 页）。
- 本目录：
  - `T06-presentation-v4.pptx` / `T06-presentation-v4.pdf`：答辩 PPT 精简可读版（**15 页**，v4，适配 **13 分钟含演示**）；保留 v3 第 1–6 页版式，合并原 P8+P9、删除重复的 P12 与偏开发日志的 P17（将缩容建连挂起修复精华并入第 14 页连续性与工程闭环），全面增大字号、精简小字与非必要英文/代码符号。
  - `逐页讲稿.md`：与 v4 每页备注一致的独立逐页口播讲稿（约 8:10 PPT 讲解 + 4:50 系统演示 = 13:00，含参数、排查根因与校验细节，便于排练与应对 Q&A）。
  - `T06-presentation-v3.pptx` / `T06-presentation-v3.pdf`：v3 备份（18 页）；旧版 v1（17 页）/v2（18 页）见 git 历史 `933bdb5` / `599d1ef`。
  - **v3 改动（2026-12-20 16:17）**：第 11 页 S0 候选措辞（50/30 不扩容、无对照差异；13/7 冲突不稳定）、第 14 页冲突周期精确为 13、15、29–31、33–38、第 15 页 fairShare 4+2 的节点内存余量解释；并修正第 15 页“（ fairShare”多余空格。页序、8:20 节奏、第 7 页 B 资料与图均不变。
  - `演示脚本.md`：8 分钟节奏、live 演示命令与可见现象、备选方案。
  - `assets/figs/`：**组员材料图**（`a_quota/cluster/cli/handoff/services/autoscaler`=A 图 1–7 选取；`c_cycle/pipeline/waterfill/replay`=C 图 1–4）+ **本组实测图**（`s0_capacity`、`e01_latency/replicas/conflict/failures`）+ **B 资料补充图**（`b_load_plan_vs_issued` 计划 vs 实测 issuedRate、`b_record_flow` 记录流向）。
  - `assets/demo-live.json`（演示短计划，仅演示用）、`assets/demo/`：**录屏 `demo-recording.mp4`（4:53 · 1920×1080 · 6.7 MB · 1.5× 加速，已裁掉开头 1.3 s 桌面画面）**、封面 `demo-cover.png`、live 实测 `transcript.md` / `demo-summary.json`。
- 说明：A、C 的原始材料在工作区 `ppt制作材料/*.zip`，B 的原始材料在 `course/.local/ppt-materials/B-资料-负载与采集.md`（均未入库）；PPT 采用其配图并标注来源（图注/署名：A 资料、C 资料）。v3 封面已填组别/选题与成员，第 4 页为按姓名的团队分工；B 资料已并入第 7 页（负载生成/观测采集/自检与 E01 同口径对比）与下方 B 对比表。
- 录屏说明：`demo-recording.mp4` 为 2026-12-20 13:40 真实运行（`cli check/status/observe/load run demo-live.json`，全屏演示面板捕获；短计划仅演示，**不是正式 E01 数据**）；已裁掉开头桌面并做 1.5× 加速（画面内计时为真实耗时）；章节与两次 live 实测见 `演示脚本.md` 第二、五节。录屏按 v1 页序录制，画面底部所写 `T06-presentation.pptx 第 10–14 页` 在当前 v3 中对应第 10–16 页（曲线/结果：10、11、13–16 页）。

## 页面结构（18 页）

1 封面（第十组 · 选题 6；组长兼汇报人 朱泽霖，组员 印伟辰、文启舟、邓昊夫） · 2 研究背景与问题 · **3 实验设计（假设与 B0/B1/B2）** · 4 团队分工 · **5 实验环境与资源预算（A）** · **6 系统架构（A）** · 7 观测与压测（B：负载生成 + 三类记录 + 自检） · **8 B2 vs B1（C）** · **9 决策四步（C）** · **10 16 rps 共享预算分配（C）** · 11 S0 参数标定（C 方法 + D 实测） · 12 正式对照设计（E01） · 13 结果总览 · 14 B2 实际扩缩容与预算冲突 · **15 预期 vs 实际** · 16 连续性与可用性 · 17 关键工程问题与修复 · 18 讨论、结论与演示。

## 对照组员材料补充/更正的内容

- **A（平台/CLI，v3 第 5–6 页）**：资源预算两命名空间（retail-dev 3000m/4608Mi、retail-control 200m/256Mi）；两 worker 3600m/5176Mi 与校正后节点分配；副本组合表（16 组合 12 可行、内存为约束、最大 6 副本：4+2 或 3+3）；两阶段部署与容量校正；5 服务与存储、Service/连接复用；自研 CLI 分层与包依赖（experiments→cli、autoscaler 经 adapters）；只读/租约边界；三模式与 B1→B2 控制权交接及失败保护。
- **C（策略/S0，v3 第 8–11 页）**：B2 与 B1 对比表；15s 决策周期（观察→纯函数决策→只改 scale→JSONL 记录）；**决策四步**（需求 = max(QPS/qpsPerPod, CPU/(requests×60%)) ±10%；缩容取 60s 窗口最大推荐、扩容立即；预算分配按压力 raw/已分副本水填；每轮缩≤1/扩≤2 且只用当前空闲资源）；16 rps 峰值水填算例（需求 4+3、内存 2496Mi、fairShare 3+3、catalog 缺 1 quota-memory）；安全/异常规则（缺失过期保持、部分无效禁缩、让位占用、写失败 /readyz）；决策 JSON 示例；S0 候选（50/30 不扩容、无对照差异；13/7 冲突不稳定；10/6 采用）与回放假设；B2 预期行为（需求合计 7、冲突 4–8 周期、recover 75–90 s）。
- **状态更新**（C 材料写作时点为冻结/正式实验前，PPT 按当前事实更新）：参数已冻结为 10/6（`cccd74a`，非 PROVISIONAL）；集群验证已完成（E01，B2 前两次被拒→修复→48/48）；全仓离线 485 项 + 集成离线 71 项通过（C 材料记 85 项控制器测试/480 项全仓）。
- **E01 实跑与回放差异**（第 15 页）：实跑 fairShare 多为 4+2（node-memory 可行组合）、carts 缺 1–2、11 冲突周期（13、15、29–31、33–38；含 2 早期）、recover≈100s；回放预测 3+3、catalog 缺 1、4–8 周期、75–90s。差异来自真实节点内存放置（fairShare 多为 4+2，当时节点内存余量放不下第 3 个 carts）、QPS 采样时序、新 Pod 就绪过渡；早期 2 周期来自新旧 Pod 计数器并入瞬时高估（演示也复现）。
- **B（负载与采集，第 7 页；原始材料 `course/.local/ppt-materials/B-资料-负载与采集.md`，验证日志 `docs/log/20261219-B-highload-validation.md`）**：
  - **负载生成**：计划 JSON 驱动（`s0-unified` 1→6→16→1 rps、48 窗 ×15s、4020 发出、浏览:加购:结算 = 70:20:10 含真实下单写库）；执行器在集群内 checkout Pod、经 Service 访问（排除宿主机网络抖动）；按秒排程、64 并发上限；`unissued` 显式计数、不静默降级；`issued`=五类结果之和、`completed`=success+4xx+5xx（不含 timeout/connectError）、`issuedRate`=issued/窗口实测秒数。
  - **观测采集**：`cli observe` 每 15s 采样、与压测共用记录目录；QPS 来自 Pod 业务计数器窗口差分（剔除健康检查与监控路由）；事件启动基线（启动时标记历史事件已见，HIGHLOAD01 70 条、运行期 0 混入）；首窗/缺样本/计数器缺失或重置 → `valid=false` 带原因，缺失≠零；图表只用 `valid=true`、无效窗留空标注，不插值不补零；120s 过期仅用于在线查询时效。
  - **自检（HIGHLOAD01，12-19 真机全档位）**：48/48 窗、4020 发出/4020 完成、0 unissued、0 4xx/5xx/timeout/connectError；峰值 15.1 rps（ramp 窗内渐升，贴合 16 rps 目标）；订单 402 笔；峰值窗 carts CPU 112m / 内存 275Mi（requests 256m/512Mi 内）。
  - **同口径对比（正式 E01；B 材料要求正式数据出来后替换自检表）**：

    | 指标 | HIGHLOAD01（自检） | B0 fixed | B1 HPA | B2 autoscaler |
    | --- | --- | --- | --- | --- |
    | 窗口有效 | 48/48 | 48/48 | 48/48 | 48/48 |
    | issued / completed | 4020 / 4020 | 4020 / 4020 | 4020 / 4020 | 4020 / 4017 |
    | 错误 | 0 | 0 | 0 | timeout 2 + connectError 1 |
    | unissued | 0 | 0 | 0 | 0 |
    | completed − issued | 0 | 0 | 0 | −3 |
    | 订单写入 | 402 | 429 | 444 | 438 |
    | 峰值 issuedRate | 15.1 rps | 15.44 | 15.40 | 15.47 |

    峰值 issuedRate 为 ramp 末窗实测（窗均速率；16 rps 目标在窗口内渐升）；E01 三组 issued=target=4020、unissued=0。图：`assets/figs/b_load_plan_vs_issued.png`（计划 vs 实测）、`b_record_flow.png`（记录流向）。

## 数据与证据位置

| 内容 | 位置 |
| --- | --- |
| E01 正式记录（meta/result/notes + analysis 图/CSV/continuity） | `docs/experiments/20261220-t05-formal/` |
| S0 容量标定与参数冻结记录 | `docs/experiments/20261220-s0-capacity/` |
| HIGHLOAD01 自检记录（B 机工作区；本机未保留） | 日志 `docs/log/20261219-B-highload-validation.md`；记录 `course/.evidence/experiments/HIGHLOAD01/records`（B 机） |
| 正式矩阵 | `src/experiments/plans/modes.json`；三组身份摘要见 `docs/experiments/20261220-t05-formal/meta.md` |
| 原始记录（工作区，不入库） | `course/.evidence/experiments/E01/`（B0/B1 成功；B2 首次失败留档）、`E01-b2/`（B2 第二次失败留档）、`E01-b2r2/`（B2 最终）、`s0-probe-1219*/`、`demo-20261220/` |

## 结论速览与限制（详见第 13–18 页与 `result.json`）

- B0、B1 均 1/1 恒定、4020/4020 成功、0 错误；B2 4020 发出/4017 成功（2 timeout+1 connectError 均在缩容瞬间）、catalog 1→4→1、carts 1→3→1、11 预算冲突周期（13、15、29–31、33–38）、recover≈100s。
- 限制：B1 不扩容是负载性质而非 HPA 全面失效（HPA 功能由 T01 诊断场景证明）；S0 为单机单副本参考，E01 每组 1 次；B2 过渡窗尾部延迟更高（最大 2603ms）；未重跑完整平台集成 8 场景/16GB/Windows 重启；T02 字典内容已核对一致，差冻结状态标记（B 材料：待 C/D 确认后提交；见 `docs/log/20261219-B-highload-validation.md`）；论文待合稿。
- 分工（v3 第 4 页）：A 平台与部署—印伟辰（环境维护、架构设计、代码质量）；B 观测与压测—文启舟；C 容量策略—邓昊夫（策略与控制器）；D 连续性、实验编排、综合结果与演示—朱泽霖（组织对照实验、缩容连续性分析、最终演示）。
