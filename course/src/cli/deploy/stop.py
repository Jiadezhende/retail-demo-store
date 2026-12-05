"""`stop` 命令骨架：先停控制方，再把业务副本缩到 0 并保留数据。

TODO(A): 实现控制方停止确认、副本缩放与 PVC/数据保留断言。
"""

from cli import output

COMMAND = "stop"
STAGE = "cli.deploy"


def run() -> int:
    """TODO(A): 执行两阶段停止并返回退出码。"""
    return output.fail(
        COMMAND,
        stage=STAGE,
        message="stop 尚未实现；骨架阶段只提供命令面与输出契约",
    )
