"""autoscaler 模式：单副本 Deployment + SA/RBAC，控制器控制副本，预留切 0。

TODO(A): 实现控制器清单渲染、SA/RBAC 与控制方断言。
"""

from collections.abc import Mapping


def check() -> Mapping[str, object]:
    """TODO(A): 校验控制器镜像、SA/RBAC 与预算后可以切换。"""
    raise NotImplementedError("TODO(A): autoscaler.check")


def start() -> Mapping[str, object]:
    """TODO(A): 启动 autoscaler 模式并把预留切 0。"""
    raise NotImplementedError("TODO(A): autoscaler.start")


def stop() -> Mapping[str, object]:
    """TODO(A): 停止控制器并确认不再写目标副本数。"""
    raise NotImplementedError("TODO(A): autoscaler.stop")


def status() -> Mapping[str, object]:
    """TODO(A): 返回 autoscaler 模式状态。"""
    raise NotImplementedError("TODO(A): autoscaler.status")
