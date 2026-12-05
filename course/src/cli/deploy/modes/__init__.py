"""三种部署模式的接口与注册表；新增模式不改 deploy 流程。

TODO(A): 实现三个模式模块与参数目录；参数由 CLI 渲染成 ConfigMap。
"""

from collections.abc import Mapping
from typing import Protocol

from . import autoscaler, fixed, hpa


class Mode(Protocol):
    """部署模式接口；deploy 只经 check / start / stop / status 驱动模式。"""

    def check(self) -> Mapping[str, object]:
        """TODO(A): 校验模式前置条件。"""
        ...

    def start(self) -> Mapping[str, object]:
        """TODO(A): 启动模式并等待就绪。"""
        ...

    def stop(self) -> Mapping[str, object]:
        """TODO(A): 停止模式的控制方。"""
        ...

    def status(self) -> Mapping[str, object]:
        """TODO(A): 返回模式当前状态。"""
        ...


# 注册表的值是模式模块：模块级同名函数满足 Mode 协议。
MODES: dict[str, Mode] = {
    "fixed": fixed,
    "hpa": hpa,
    "autoscaler": autoscaler,
}

__all__ = ["MODES", "Mode"]
