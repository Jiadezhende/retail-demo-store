# 2026-12-20 D｜T06 答辩 PPT（15 页）、演示脚本与 live 演示

- 分支/PR：`exp/t05-formal-20261220`（PR #31 追加）；交付索引 `docs/presentation/README.md`，同步 `docs/index.md`。
- 交付物：
  - `docs/presentation/T06-presentation.pptx`（15 页；逐页讲稿在备注，8 分钟节奏）＋ `T06-presentation.pdf` 备份；
  - `docs/presentation/演示脚本.md`（8 分钟讲解节奏、live 命令与可见现象、保存曲线备选、完整 E01 复核命令、现场注意）；
  - `docs/presentation/assets/figs/`：S0 容量曲线、E01 ramp 延迟对比、B2 副本时间线、需求/公平份额/最终副本、逐窗失败 5 张图；
  - `docs/presentation/assets/demo-live.json`（演示短计划，仅演示用）与 `assets/demo/{transcript.md,demo-summary.json}`。
- PPT 主线：固定预算与请求驱动负载（CPU-HPA 不触发）→ 自研闭环（观测/三类记录、QPS+CPU 共享预算策略、S0 标定、E01 三组、连续性、5 项工程修复）→ 结果与限制；数据来自 `docs/experiments/20261220-s0-capacity/` 与 `20261220-t05-formal/`。
- live 演示（2026-12-20 04:27–04:35，本机）：`deploy autoscaler` → `observe --duration 470` → `load run demo-live.json`（1→6→16→1 rps，26 窗）。结果：26/26 窗有效、2340 发出/2339 成功、1 connectError（缩容瞬间）、0 unissued；carts 1→2→3→2→1、catalog 1→2→4→3→2→1，冲突 10 周期（短计划放大 Pod 集合变化时 QPS 采样尖峰；正式 E01 为 11 周期）；`cli status`/`kubectl get pods` 快照见 `assets/demo/transcript.md`。
- 环境：演示后 `restore` 报 `Allocatable correction lost`（宿主中断后需重校）→ `kind_cluster.py correct`（14.9 s）→ `restore` ok（orders/cartItems/checkoutKeys=0、fixed）→ `cli check` 通过。
- 说明与限制：图表脚本在 `.local`（不入库）；PPT 用 python-pptx 生成并用渲染检查 15 页版式；论文未动（按用户先做 PPT/demo）；C 的 S0 文档未单独入库，数值以 S0/参数记录为准；B1 不扩容、E01 每组一次、过渡窗覆盖放宽等限制已写入 PPT 第 14 页与 README。
