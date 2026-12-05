"""批量评测的矩阵、调用与重跑接口（骨架）。

只用 subprocess 调 ``python -m cli ...``，读 JSON 不解析日志；不 import
cli/autoscaler；不访问集群、不改副本。每条实验是一次子进程，参数、退出码与
证据路径都从 CLI 的 stdout JSON 读取，不猜文件位置。

TODO(D): 实现矩阵校验、子进程超时/取消/清理、失败重试与跳过、结果归档；
子进程由本层持有，不依赖 PID 文件。
"""
from collections.abc import Mapping, Sequence
from pathlib import Path
from threading import Event


def load_matrix(path: Path) -> Mapping[str, object]:
    """读取并校验实验矩阵 JSON（只读文件，不调用子进程）。

    TODO(D): 确认矩阵字段（实验编号、模式、负载参数、节点预算等）与
    manifest.MANIFEST_FIELDS 的对应关系。
    """
    raise NotImplementedError("TODO(D): 实现 batch.load_matrix")


def invoke_cli(argv: Sequence[str], *, timeout: float) -> Mapping[str, object]:
    """执行一条 CLI 命令并返回其 JSON 结果（骨架不调用子进程）。

    ``argv`` 是 ``python -m cli`` 之后的参数，例如
    ``("query", "services")``；超时与退出码由调用方处理。

    TODO(D): 用 subprocess 执行并收集 stdout/stderr 与退出码；stdout 不是
    单个合法 JSON 或退出码非 0 时返回结构化失败，不解析日志。
    """
    raise NotImplementedError("TODO(D): 实现 batch.invoke_cli")


def run_matrix(
    matrix: Mapping[str, object],
    *,
    stop_event: Event,
) -> Sequence[Mapping[str, object]]:
    """按矩阵串行执行实验并汇总每条结果（骨架不编排）。

    TODO(D): 串行顺序、失败重试与跳过、stop_event 取消、manifest 与产物归档；
    每组实验只允许策略不同，其余条件由 manifest.validate 对齐。
    """
    raise NotImplementedError("TODO(D): 实现 batch.run_matrix")
