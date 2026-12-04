"""collection 脚本接口；实现与 CLI 参数均待补齐。"""
from collections.abc import Mapping
from pathlib import Path
from threading import Event


def collect(config: Path, *, experiment_id: str, output_dir: Path, stop_event: Event) -> Mapping[str, object]:
    """TODO(B): 采集指标与事件，保留 UTC 时间、服务名和 Pod UID，不操作副本。"""
    raise NotImplementedError("TODO(B): 实现 collection.collect")
