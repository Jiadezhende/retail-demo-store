"""fixed 模式：无控制器，副本由 CLI 参数决定，预留占位保持。

TODO(A): 实现参数渲染、副本设置与控制方断言。
"""

from collections.abc import Mapping


def check() -> Mapping[str, object]:
    """TODO(A): 校验当前环境可以切换到 fixed 模式。"""
    raise NotImplementedError("TODO(A): fixed.check")


def start() -> Mapping[str, object]:
    """TODO(A): 启动 fixed 模式并保持预留占位。"""
    raise NotImplementedError("TODO(A): fixed.start")


def stop() -> Mapping[str, object]:
    """TODO(A): 停止 fixed 模式的控制方。"""
    raise NotImplementedError("TODO(A): fixed.stop")


def status() -> Mapping[str, object]:
    """TODO(A): 返回 fixed 模式状态。"""
    raise NotImplementedError("TODO(A): fixed.status")
