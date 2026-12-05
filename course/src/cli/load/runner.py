"""`load run --plan <路径>` 命令骨架：前台执行四阶段负载。

TODO(B): 按计划执行四阶段负载，记录压测端事实（到达/发出/完成、结果分类、
延迟分位、业务完成与阶段标记），写 load.jsonl 与 summary.json；不查集群。
"""

from pathlib import Path

from cli import output

COMMAND = "load run"
STAGE = "cli.load"


def run(*, plan: Path) -> int:
    """TODO(B): 执行负载计划并写压测记录。"""
    return output.fail(
        COMMAND,
        stage=STAGE,
        message="load run 尚未实现；骨架阶段只提供命令面与输出契约",
    )
