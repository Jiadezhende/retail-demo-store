# 2026-12-20 D｜T06 PPT 并入 A/C 材料与口径对齐（17 页）

- 依据：`ppt制作材料/A-platform-cli-20261219.zip`、`C-autoscaler-s0-20261220.zip`（工作区，未入库）；解压到 `.local/ppt-materials/`；配图拷入 `docs/presentation/assets/figs/`（A：`a_quota/cluster/cli/handoff` 等 6 张；C：`c_cycle/pipeline/waterfill/replay` 4 张），图注/README 署名来源。
- 结构由 15 页调整为 **17 页**：新增第 3–4 页（A：资源预算/部署边界/服务/自研 CLI/控制权交接）、第 7–9 页（C：B2 vs B1、一个决策周期、决策四步、16 rps 水填充分配）；原“局限+结论”合并为第 17 页；其余重编号（S0=10、E01 设计=11、结果=12、时间线=13、预期 vs 实际=14、连续性=15、工程修复=16）。
- 更正/补充要点：
  - 需求公式 `max(QPS/qpsPerPod, CPU/(requests×60%))`、±10% 容差、60 s 缩容稳定窗、压力 `raw/已分配副本` 水填、每轮缩≤1/扩≤2、只用当前空闲资源（原来只写了 QPS 候选，缺 CPU 取大/稳定/压力分配）。
  - 16 rps 算例：内存 2496Mi、需求 4+3、fairShare 3+3、catalog 缺 1（quota-memory）、决策 JSONL 示例；安全/异常规则 5 条（缺失过期保持、部分无效禁缩、让位占用、写失败 /readyz、RBAC 与并发）。
  - S0：候选 50/30 vs 13/7 vs 10/6 的回放对比；回放假设（新 Pod 次周期就绪、节点非瓶颈、QPS∝rps）与预期（3+3、catalog 缺 1、4–8 周期、recover 75–90 s）。
  - 预期 vs 实际：实跑 fairShare 多为 4+2（node-memory 可行组合）、carts 缺 1–2、11 周期（含 2 早期）、recover≈100 s；差异归因（节点内存放置、QPS 采样时序、新 Pod 过渡、早期计数器并入高估）。
  - 状态更新（C 材料写于冻结/正式实验前）：10/6 已冻结（cccd74a，非 PROVISIONAL）；E01 已执行（B2 前两次被拒→修复→48/48）；全仓 485 项 + 集成 71 项离线测试通过。
  - HPA 数据统一：S0 单副本 16 rps 峰值约 83m；E01 B1 峰值 32m（catalog）/57m（carts）；均 < 154m。
- 重导出 `T06-presentation.pdf`；`README.md`、`演示脚本.md` 按 17 页与 8:20 讲稿节奏更新；17 页逐页渲染检查。
