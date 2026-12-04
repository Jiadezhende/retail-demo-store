"""analysis 脚本接口；实现与 CLI 参数均待补齐。"""
from collections.abc import Sequence
from pathlib import Path


def analyze(input_dir: Path, *, output_dir: Path) -> Sequence[Path]:
    """TODO(B): 关联记录并输出统计与图表，保留失败和未满足需求；评价口径由 T05 定义。"""
    raise NotImplementedError("TODO(B): 实现 analysis.analyze")
