"""experiments：批量评测编排与归档（评测层 D）。

边界（README_NEW 第 1、5 节）：

- 只通过 subprocess 调 ``python -m cli ...``；读 CLI 的 JSON，不解析日志。
- 不 import ``cli.*`` 或 ``autoscaler``，不直连集群，不改副本。
- 编排（跑几组、什么顺序、失败重试与归档）在这一层；CLI 不知道实验与矩阵。

产物在 ``course/.evidence/experiments/<id>/``：manifest.json、records/、raw/、
figures/。TODO(D): 入口接 batch.run_matrix，补 manifest、连续性与分析实现。
"""
