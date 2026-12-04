"""experiments 脚本接口；实现与 CLI 参数均待补齐。"""
from collections.abc import Mapping
from pathlib import Path
from threading import Event


def run(config: Path, *, experiment_id: str, output_dir: Path, stop_event: Event) -> Mapping[str, object]:
    """TODO(B): 编排 S0 或对照运行、冻结配置，管理子进程与异常清理；D 统一执行。"""
    raise NotImplementedError("TODO(B): 实现 experiments.run")
