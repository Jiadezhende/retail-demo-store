"""共用指标访问；采集口径由 T02 维护，不决定伸缩行为。"""
from collections.abc import Mapping
from datetime import datetime


def query(
    *,
    endpoint: str,
    expression: str,
    at: datetime,
    timeout_seconds: float,
) -> Mapping[str, object]:
    """TODO(B): 查询与解析，保留数据时间/窗口/单位/有效性及错误。

    具体后端与指标字典待核实；不得把缺失或异常响应替换为零。
    """
    raise NotImplementedError("TODO(B): 实现指标查询")
