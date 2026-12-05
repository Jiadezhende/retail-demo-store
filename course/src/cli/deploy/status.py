"""`status [--check]` 命令骨架。

TODO(A): 输出当前模式、副本与指标快照；--check 交给 selfcheck 执行预算、
归属、共享状态、重启、多实例接流与伸缩证据检查。
"""

from cli import output

COMMAND = "status"
STAGE = "cli.deploy"


def run(*, check: bool = False) -> int:
    """TODO(A): 查询状态，check 为真时附带环境检查结果。"""
    return output.fail(
        COMMAND,
        stage=STAGE,
        message="status 尚未实现；骨架阶段只提供命令面与输出契约",
    )
