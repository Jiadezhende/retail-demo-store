"""environment 脚本接口；实现与 CLI 参数均待补齐。"""
from collections.abc import Mapping
from pathlib import Path
from typing import Literal


def deploy(config: Path) -> Mapping[str, object]:
    """TODO(A): 部署与核验；遵守阶段确认边界，复用现有集群工具。"""
    raise NotImplementedError("TODO(A): 实现 environment.deploy")


def restore(config: Path) -> Mapping[str, object]:
    """TODO(A): 恢复实验初始状态并保存核验结果。"""
    raise NotImplementedError("TODO(A): 实现 environment.restore")


def switch_mode(config: Path, *, mode: Literal["B0", "B1", "B2"]) -> Mapping[str, object]:
    """TODO(A): 先停旧控制方并确认停止，再启用新模式；通过公开入口控制 B2。"""
    raise NotImplementedError("TODO(A): 实现 environment.switch_mode")
