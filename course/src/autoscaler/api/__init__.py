"""只读控制器快照接口；不写副本、不改模式、不访问集群。

对应 /healthz、/readyz、/status 与 /metrics；只返回控制器自身状态，
不得作为修改副本或触发协调的入口。
"""
from collections.abc import Mapping


def healthz() -> Mapping[str, object]:
    """TODO(C): 返回进程存活状态；只读，不触发协调或集群访问。"""
    raise NotImplementedError("TODO(C): 实现 /healthz")


def readyz() -> Mapping[str, object]:
    """TODO(C): 返回就绪状态；配置或适配器未就绪时不得报告就绪。"""
    raise NotImplementedError("TODO(C): 实现 /readyz")


def status_snapshot() -> Mapping[str, object]:
    """TODO(C): 返回最近一次决策、历史状态与停止进度；只读快照。"""
    raise NotImplementedError("TODO(C): 实现 /status")


def metrics() -> Mapping[str, object]:
    """TODO(C): 返回控制器自身指标；不采集业务指标，也不替 T02 定义口径。"""
    raise NotImplementedError("TODO(C): 实现 /metrics")
