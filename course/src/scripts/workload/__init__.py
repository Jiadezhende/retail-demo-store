"""workload 脚本接口；实现与 CLI 参数均待补齐。"""
from collections.abc import Mapping
from pathlib import Path
from threading import Event


def run(config: Path, *, experiment_id: str, output_dir: Path, stop_event: Event) -> Mapping[str, object]:
    """TODO(B): 复用购物负载、隔离会话，核对订单并记录目标/发出/完成量。"""
    raise NotImplementedError("TODO(B): 实现 workload.run")
