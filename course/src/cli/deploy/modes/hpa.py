"""hpa 模式：两个 HPA 控制副本，预留占位保持。

TODO(A): 实现 HPA 清单渲染、指标可用性检查与控制方断言。
"""

from collections.abc import Mapping


def check() -> Mapping[str, object]:
    """TODO(A): 校验指标可用且可以切换到 hpa 模式。"""
    raise NotImplementedError("TODO(A): hpa.check")


def start() -> Mapping[str, object]:
    """TODO(A): 启动 hpa 模式并保持预留占位。"""
    raise NotImplementedError("TODO(A): hpa.start")


def stop() -> Mapping[str, object]:
    """TODO(A): 停止 HPA 并撤销其控制。"""
    raise NotImplementedError("TODO(A): hpa.stop")


def status() -> Mapping[str, object]:
    """TODO(A): 返回 hpa 模式状态。"""
    raise NotImplementedError("TODO(A): hpa.status")
