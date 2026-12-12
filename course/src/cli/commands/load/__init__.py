"""压测命令：`load run --plan` 前台执行分阶段负载并写压测端记录。

runner 把计划切成固定窗口，逐窗口驱动固定执行器 Pod 内的有界 Node
进程（executor.js）发出真实购物流量；verify 只用压测端记录做一致性核对。
记录写 load.jsonl 与 load-summary.json；本命令不查集群业务状态。
"""
