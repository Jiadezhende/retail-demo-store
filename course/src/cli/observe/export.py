"""observe 的归一化与导出骨架，不作为独立命令暴露。

TODO(B): 把采样结果归一为 cluster / events 记录并返回证据路径。
"""

from collections.abc import Mapping
from pathlib import Path


def export(*, records_dir: Path) -> Mapping[str, object]:
    """TODO(B): 归一化并导出记录；由 observe 在收尾时调用。"""
    raise NotImplementedError("TODO(B): 实现观测记录导出")
