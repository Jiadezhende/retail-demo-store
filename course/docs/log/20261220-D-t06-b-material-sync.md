# 2026-12-20 D｜T06 并入 B 资料（负载与采集）与 PR #30 处置

- B 资料：`B-资料-负载与采集.md`（微信临时文件，已拷到 `course/.local/ppt-materials/B-资料-负载与采集.md`，未入库；基线 master `02c11fb`，含 PR #27 并发修复、PR #29 HIGHLOAD01 日志）。
- 先合 master：`git merge origin/master`（`f299aa9`）带入 PR #29 的 `docs/log/20261219-B-highload-validation.md`；本分支原有 18 页 v2 与 B 日志无冲突。
- 第 7 页（B）补充（仍 18 页、8:20 节奏）：左栏补负载生成/流量口径（计划 JSON、集群内 checkout Pod 经 Service、64 并发、unissued 显式计数、issued/completed/issuedRate）与观测/校验（Pod 计数器差分、事件启动基线、valid=false 原因、图表只用 valid=true 不插值）；右栏补 HIGHLOAD01 自检（48/48、4020/4020、峰值 15.1 rps、订单 402、70 条事件基线、carts 112m/275Mi）与 E01 同口径对比（三组 48/48、4020 发出、completed 4020/4020/4017、unissued 0、订单 429/444/438）；原底部四阶段块替换为 B 建议图 `b_load_plan_vs_issued.png`（计划速率 vs 实测 issuedRate，E01 三组重合）；第 7 页备注按新内容收紧，时间仍 2:20–2:55。
- 新图（`.local/charts_b_t06.py` 生成，数据取 E01 B0/B1/B2 的 `load.jsonl`）：`assets/figs/b_load_plan_vs_issued.png`（2380×360）、`b_record_flow.png`（2380×780，记录流向示意，放 README/问答备用）。
- 文档：`README.md` 扩写 B 条目并加「B 自检与 E01 同口径对比」表、B 材料/图/HIGHLOAD01 记录位置与 T02 字典待冻结说明；`演示脚本.md` 更新第 7 页要点与 B 口径；`T06-presentation-v2.pdf` 重导出（18 页，2,682,480 B）；`T06-demo-package.zip` 重打（14,393,667 B，26 项，testzip 通过）。
- PR #30（`feat/s0-qps-per-pod`，catalog 10 / carts 6，PROVISIONAL）**按被取代关闭、不合并**：本分支 `cccd74a` 已把 10/6 冻结（含 S0 记录、autoscaler 文档与测试），正式 E01 已在冻结参数下完成；合并 #30 会把 `params.json` 退回 PROVISIONAL 并与 #31 的 note 冲突；其远端分支已删除。已在 PR 留言说明；S0 候选/回放依据保留在 S0 记录。
- 校验：第 7 页重渲染版式正常（文字/图/页脚无重叠）；PPT 18 页；PDF 18 页；zip 26 项。未动集群、未重录视频、未改其他页。
- 待办：T02 字段字典仍差冻结状态标记（B 材料：待 C/D 确认后提交；内容已与实现核对一致）；B 的 HIGHLOAD01 原始记录在 B 机，本机未保留。
