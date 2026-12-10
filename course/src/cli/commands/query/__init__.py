"""只读查询命令：`query services`、`query pods` 与 `events`。

服务级与 Pod 级视图、事件流；读取集群实时状态与 observe 落盘的记录，
不依赖任何后台进程在线，不改集群。运行环境由 cli.services.runtime.Session
组装（query/observe/load 共用）。字段口径见 course/docs/tasks/T02_字段字典.md。
"""
