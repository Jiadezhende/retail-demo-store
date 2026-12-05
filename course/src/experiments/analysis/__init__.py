"""关联、统计与绘图；只读 records，不碰集群。

输入是 ``records/`` 下的 load / cluster / events 三类记录，输出是统计结果与
最终图。不推断单条请求，也不替别的组件补记录。

TODO(D): 实现 analyze / summarize；评价口径由 T05 维护，这里不定义口径。
"""
from collections.abc import Mapping, Sequence
from pathlib import Path


def analyze(records_dir: Path) -> Mapping[str, object]:
    """读取三类记录做关联与统计，只读不写。

    TODO(D): 窗口对齐后再统计；缺失或无效窗口不得记成零。
    """
    raise NotImplementedError("TODO(D): 实现 analysis.analyze")


def summarize(analysis: Mapping[str, object], *, output_dir: Path) -> Sequence[Path]:
    """由统计结果生成 summary 与最终图，只写 output_dir。

    TODO(D): 只留最终图，中间产物与调参截图不落盘。
    """
    raise NotImplementedError("TODO(D): 实现 analysis.summarize")
