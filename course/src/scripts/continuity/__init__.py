"""continuity 脚本接口；实现与 CLI 参数均待补齐。"""
from collections.abc import Mapping
from pathlib import Path
from threading import Event


def run(config: Path, *, experiment_id: str, output_dir: Path, stop_event: Event) -> Mapping[str, object]:
    """TODO(D): 在 HPA/B2 停用后串行执行 C1/C2；正式 B2 仅观察，不手动伸缩。"""
    raise NotImplementedError("TODO(D): 实现 continuity.run")
