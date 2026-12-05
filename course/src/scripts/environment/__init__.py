"""T01 环境公开接口；所有修改操作通过集群 Lease 串行执行。"""
from collections.abc import Mapping
from pathlib import Path
from typing import Literal


def deploy(config: Path) -> Mapping[str, object]:
    """在已获准的第二阶段部署固定副本商城；镜像须先经 images 准备。"""
    from .retail import RetailEnvironment

    return RetailEnvironment(config, "deploy").deploy()


def restore(config: Path) -> Mapping[str, object]:
    """停止写入，清空已登记卷内业务数据，保留 PVC/PV 并返回 B0。"""
    from .retail import RetailEnvironment

    return RetailEnvironment(config, "restore").restore()


def switch_mode(config: Path, *, mode: Literal["B0", "B1", "B2"]) -> Mapping[str, object]:
    """先校验目标，再停旧控制方并确认停止，最后启用新模式。"""
    from .retail import RetailEnvironment

    return RetailEnvironment(config, "switch").switch_mode(mode)
