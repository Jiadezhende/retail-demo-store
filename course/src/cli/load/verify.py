"""压测结果核对骨架，不作为独立命令暴露。

TODO(B): 核对订单与业务完成数，只使用压测端记录，不反推集群状态。
"""

from collections.abc import Mapping
from pathlib import Path


def verify(*, summary: Path) -> Mapping[str, object]:
    """TODO(B): 核对订单与业务结果；由 load 收尾时调用。"""
    raise NotImplementedError("TODO(B): 实现订单与业务结果核对")
