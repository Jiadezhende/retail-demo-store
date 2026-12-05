"""纯容量计算，不访问网络、文件或系统时钟。"""
from collections.abc import Mapping
from datetime import datetime


def decide(
    *,
    metrics: Mapping[str, object],
    resources: Mapping[str, object],
    parameters: Mapping[str, object],
    history: Mapping[str, object],
    now: datetime,
) -> Mapping[str, object]:
    """返回候选/最终目标、预算判断、原因及新历史状态。

    TODO(C): 明确类型；实现双服务预算分配、单节点可放置性、
    缩容稳定窗口与异常指标保护。now 必须显式传入 UTC 时间。
    """
    raise NotImplementedError("TODO(C): 实现纯容量决策")
