"""共用结构化数据读写；不定义实验结论或业务字段口径。"""
from collections.abc import Mapping, Sequence
from pathlib import Path


def append_records(path: Path, records: Sequence[Mapping[str, object]]) -> None:
    """TODO(B): 确定序列化格式、追加规则与失败处理，不覆盖历史运行。"""
    raise NotImplementedError("TODO(B): 实现记录追加")


def read_records(path: Path) -> Sequence[Mapping[str, object]]:
    """TODO(B): 读取并校验格式；损坏或缺失数据不得静默忽略。"""
    raise NotImplementedError("TODO(B): 实现记录读取")
